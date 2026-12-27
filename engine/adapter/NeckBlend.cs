using System;
using System.Collections.Generic;
using System.Linq;
using Godot;

namespace NpcWorld.Adapter;

/// <summary>
/// Makes a body's skin texture continue a head's face texture (docs/design.md, Seamless skin).
/// Only the texture changes, never the mesh, and only this NPC's copy of it:
///
/// 1. Tone: the whole skin is multiplied by one colour, so the body is the colour of the cheeks.
/// 2. Strip: every head and body has a strip in its texture for the skin next to the seam, laid out
///    the same way: angle around the neck across it (0 at the front), distance from the seam down
///    it. The head's strip is mirrored over the seam into the body's, and fades out. At the seam
///    both sides show the same texels, so there is no line; hair fades sooner than skin.
/// </summary>
public static class NeckBlend
{
    private const float MinTone = 0.4f, MaxTone = 2.5f;      // linear; beyond this they are not meant to match
    private const float HeadShare = 0.6f;                    // of the head's strip used: the rest nears the jaw
    private const float HairReach = 0.3f;                    // of the body's strip that hair at the nape reaches
    private const int EdgeRows = 4;                          // rows the importer repeats above a strip

    private static readonly float[] Linear = Enumerable.Range(0, 256).Select(i => new Color(i / 255f, 0, 0).SrgbToLinear().R).ToArray();

    private static byte Byte(float linear) =>
        (byte)Math.Clamp((int)(new Color(Math.Clamp(linear, 0f, 1f), 0, 0).LinearToSrgb().R * 255 + 0.5f), 0, 255);

    /// <summary>The strip's first and last row in a texture h rows high, from the mesh's extras
    /// (neck_strip; docs/formats/neck_contract.md). Null for a mesh without one.</summary>
    private static (int Top, int Rows)? StripOf(MeshInstance3D mesh, int h)
    {
        if (!mesh.HasMeta("extras") || !mesh.GetMeta("extras").AsGodotDictionary().TryGetValue("neck_strip", out var v))
            return null;
        var rows = v.AsGodotArray();
        int top = Mathf.RoundToInt((float)rows[0].AsDouble() * h), end = Mathf.RoundToInt((float)rows[1].AsDouble() * h);
        return end - top > 1 && top >= 0 && end <= h ? (top, end - top) : null;
    }

    /// <summary>Gives the body (and not its garments) a skin that continues the face.
    /// Returns what was done, for the log, or null if head or body has no strip.</summary>
    public static string? Apply(AssetCache cache, IEnumerable<MeshInstance3D> body, string skinFile, IEnumerable<MeshInstance3D> head, Skeleton3D headSkeleton, string faceFile)
    {
        // a face belongs to one head, so the two pictures decide the result: NPCs with both share it
        var meshes = body.Where(m => HasStrip(m)).ToList();
        var headMeshes = head.ToList();
        if (meshes.Count == 0 || !headMeshes.Any(HasStrip))
            return null;
        var texture = cache.Share($"skin {cache.Hash(skinFile)} {cache.Hash(faceFile)}",
                                  () => Blend(meshes[0], skinFile, headMeshes, headSkeleton, faceFile));
        foreach (var mesh in meshes)
            for (int s = 0; s < mesh.Mesh.GetSurfaceCount(); s++)
                if (mesh.GetSurfaceOverrideMaterial(s) is BaseMaterial3D mat)
                    mat.AlbedoTexture = texture;
        return texture.GetMeta(Done).AsString();
    }

    private const string Done = "done";                      // on a blended texture: what was done, for the log

    private static bool HasStrip(MeshInstance3D mesh) => StripOf(mesh, 4096) is not null;

    private static ImageTexture Blend(MeshInstance3D body, string skinFile, List<MeshInstance3D> headMeshes, Skeleton3D headSkeleton, string faceFile)
    {
        var face = Load(faceFile);
        var skin = Load(skinFile);
        int w = skin.GetWidth(), h = skin.GetHeight();
        var f = headMeshes.Select(m => StripOf(m, face.GetHeight())).First(s => s is not null)!.Value;
        var (top, rows) = StripOf(body, h)!.Value;

        // the head's strip, at the size of the body's
        var part = face.GetRegion(new Rect2I(0, f.Top, face.GetWidth(), Math.Max((int)(f.Rows * HeadShare), 1)));
        part.Resize(w, rows, Image.Interpolation.Lanczos);
        byte[] over = part.GetData(), data = skin.GetData();
        var faceTone = Cheeks(headMeshes, headSkeleton, face) ?? Front(over, 0, rows, w);
        var skinTone = Front(data, top, rows, w);
        var tone = new float[3];
        for (int c = 0; c < 3; c++)
            tone[c] = Math.Clamp(faceTone[c] / Math.Max(skinTone[c], 1e-3f), MinTone, MaxTone);

        var table = tone.Select(t => Linear.Select(x => Byte(x * t)).ToArray()).ToArray();
        for (int i = 0; i < data.Length; i++)
            data[i] = table[i % 3][data[i]];

        float light = faceTone.Sum();
        for (int y = Math.Max(top - EdgeRows, 0); y < top + rows; y++)
        {
            int row = Math.Max(y - top, 0);
            float d = (row + 0.5f) / rows;
            for (int x = 0; x < w; x++)
            {
                int a = (row * w + x) * 3, b = (y * w + x) * 3;
                float skinness = Smooth(((Linear[over[a]] + Linear[over[a + 1]] + Linear[over[a + 2]]) / light - 0.08f) / 0.17f);
                float share = 1 - Smooth(d / Mathf.Lerp(HairReach, 1f, skinness));
                for (int c = 0; c < 3; c++)
                    data[b + c] = Byte(Mathf.Lerp(Linear[data[b + c]], Linear[over[a + c]], share));
            }
        }
        var image = Image.CreateFromData(w, h, false, Image.Format.Rgb8, data);
        image.GenerateMipmaps();
        AssetLoader.Squeeze(image);
        var texture = ImageTexture.CreateFromImage(image);
        texture.SetMeta(Done, $"skin tone x{tone[0]:0.00} {tone[1]:0.00} {tone[2]:0.00} to match the face");
        return texture;
    }

    private static Image Load(string file)
    {
        var image = Image.LoadFromFile(file);
        image.Convert(Image.Format.Rgb8);
        return image;
    }

    private static float Smooth(float x)
    {
        x = Math.Clamp(x, 0f, 1f);
        return x * x * (3 - 2 * x);
    }

    /// <summary>The median colour of the cheeks (linear), 2 to 4 cm below the eyes and outside the teeth: skin without hair,
    /// beard or lips, and lit, where a photo's neck is often in the chin's shade. Null without eye bones.</summary>
    private static float[]? Cheeks(List<MeshInstance3D> head, Skeleton3D skeleton, Image face)
    {
        int left = skeleton.FindBone("LeftEye"), right = skeleton.FindBone("RightEye");
        if (left < 0 || right < 0)
            return null;
        Vector3 l = skeleton.GetBoneGlobalRest(left).Origin, r = skeleton.GetBoneGlobalRest(right).Origin, middle = (l + r) / 2;
        var found = new List<Color>();
        foreach (var mesh in head.Where(m => StripOf(m, face.GetHeight()) is not null))
        for (int s = 0; s < mesh.Mesh.GetSurfaceCount(); s++)      // a split head's cheeks are on its face's surface
        {
            var verts = ((ArrayMesh)mesh.Mesh).SurfaceGetArrays(s)[(int)Mesh.ArrayType.Vertex].AsVector3Array();
            var uvs = FaceFront.HeadUv((ArrayMesh)mesh.Mesh, s);     // in the head's texture
            for (int i = 0; i < verts.Length; i++)
            {
                var p = verts[i] - middle;
                if (p.Y is < -0.02f and > -0.042f && Math.Abs(p.X) is > 0.031f and < 0.055f && p.Z > -0.02f)
                    found.Add(face.GetPixel(Math.Clamp((int)(uvs[i].X * face.GetWidth()), 0, face.GetWidth() - 1),
                                            Math.Clamp((int)(uvs[i].Y * face.GetHeight()), 0, face.GetHeight() - 1)).SrgbToLinear());
            }
        }
        if (found.Count < 10)
            return null;
        float Middle(Func<Color, float> of) => found.Select(of).Order().ElementAt(found.Count / 2);
        return [Middle(c => c.R), Middle(c => c.G), Middle(c => c.B)];
    }

    /// <summary>The median colour of a strip's front half, from ear to ear (linear): skin, not hair.</summary>
    private static float[] Front(byte[] data, int top, int rows, int w)
    {
        var median = new float[3];
        for (int c = 0; c < 3; c++)
        {
            var count = new int[256];
            int total = 0;
            for (int y = top; y < top + rows; y++)
                for (int x = 0; x < w; x++)
                    if (x < w / 4 || x >= w - w / 4)
                    {
                        count[data[(y * w + x) * 3 + c]]++;
                        total++;
                    }
            int v = 0;
            for (int seen = count[0]; seen * 2 < total; seen += count[v])
                v++;
            median[c] = Linear[v];
        }
        return median;
    }
}
