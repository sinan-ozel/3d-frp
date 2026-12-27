using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using Godot;
using YamlDotNet.Serialization;
using YamlDotNet.Serialization.NamingConventions;

namespace NpcWorld.Adapter;

/// <summary>
/// Gives a head's face a surface and a picture of its own (docs/high_res_textures.md, step 2). In the
/// head's own texture the face is a small island, about 350 pixels across; a portrait has about 1000.
///
/// The head's folder has front.yaml and front.png (tools/face_photo/fit.py --front), the face its
/// faces/&lt;name&gt;.front.png. The head's mesh is split as it is loaded: the faces whose middle, in the
/// head's UVs, is on a white texel of front.png become a second surface, its UVs made from the mesh's
/// points (front.yaml's uv: the face seen from straight in front), textured with the face's picture.
/// The rest stays surface 0, with the head's texture. Both surfaces carry the head's own UVs in
/// CUSTOM0 (for the lids' shading and the neck's blend). The fit paints both pictures from the same
/// colours, so where the surfaces meet they agree. A head or face without the files is left as it is.
/// </summary>
public static class FaceFront
{
    public const string Spec = "front.yaml", Mask = "front.png", Picture = ".front.png";

    private static readonly IDeserializer Yaml = new DeserializerBuilder()
        .WithNamingConvention(UnderscoredNamingConvention.Instance)
        .IgnoreUnmatchedProperties()
        .Build();

    private sealed class FrontSpec
    {
        public List<List<double>> Uv { get; set; } = [];
        public List<int> Size { get; set; } = [];
        public int Faces { get; set; }
    }

    /// <summary>Whether the mesh was split here: its surfaces carry the head's UVs in CUSTOM0.</summary>
    public const string SplitMeta = "face_front";

    /// <summary>Splits HEAD's meshes and textures the face with FACE's picture (FACE: the face's path
    /// without .png). What was done, for the log, or null if the head or the face has no front.</summary>
    public static string? Apply(AssetLoader loader, Node3D head, string headFolder, string face)
    {
        string specPath = Path.Combine(headFolder, Spec), maskPath = Path.Combine(headFolder, Mask), picturePath = face + Picture;
        if (!File.Exists(specPath) || !File.Exists(maskPath) || !File.Exists(picturePath))
            return null;
        var spec = Yaml.Deserialize<FrontSpec>(File.ReadAllText(specPath));
        if (spec.Uv.Count != 2 || spec.Uv.Any(r => r.Count != 4))
            throw new InvalidDataException($"{specPath}: uv is not 2 rows of 4");
        var picture = loader.Texture(picturePath)!;
        var key = loader.Cache.Hash([specPath, maskPath]);
        var done = new List<string>();
        foreach (var mi in AssetLoader.Walk(head).OfType<MeshInstance3D>())
        {
            if (mi.Mesh is not ArrayMesh mesh || mesh.GetSurfaceCount() != 1)
                continue;
            var split = loader.Cache.Share($"front {key} {mesh.GetInstanceId()}", () => Split(mesh, spec, Image.LoadFromFile(maskPath)));
            if (split.GetSurfaceCount() != 2)
                continue;
            var look = mi.GetSurfaceOverrideMaterial(0) ?? mesh.SurfaceGetMaterial(0);
            mi.Mesh = split;
            mi.SetMeta(SplitMeta, true);
            mi.SetSurfaceOverrideMaterial(0, look);
            var front = (BaseMaterial3D)look.Duplicate();
            front.AlbedoTexture = picture;
            front.Transparency = BaseMaterial3D.TransparencyEnum.Disabled;    // the picture has no see-through parts
            front.CullMode = BaseMaterial3D.CullModeEnum.Back;
            mi.SetSurfaceOverrideMaterial(1, front);
            int faces = split.SurfaceGetArrayIndexLen(1) / 3;
            if (spec.Faces > 0 && faces != spec.Faces)
                GD.PushWarning($"{specPath}: {spec.Faces} faces on the face's surface, but {faces} here: is the mask the head's?");
            done.Add($"the face on a surface of its own ({faces} faces, {picture.GetWidth()} x {picture.GetHeight()})");
        }
        return done.Count > 0 ? string.Join("; ", done) : null;
    }

    /// <summary>The head's own UVs of a surface: CUSTOM0 on a split mesh, its UVs otherwise.</summary>
    public static Vector2[] HeadUv(ArrayMesh mesh, int surface)
    {
        var arrays = mesh.SurfaceGetArrays(surface);
        var custom = arrays[(int)Mesh.ArrayType.Custom0];
        if (custom.VariantType == Variant.Type.PackedFloat32Array)
        {
            var f = custom.AsFloat32Array();
            return Enumerable.Range(0, f.Length / 2).Select(i => new Vector2(f[2 * i], f[2 * i + 1])).ToArray();
        }
        if (custom.VariantType == Variant.Type.PackedByteArray)            // as Godot hands RG_FLOAT back
        {
            var b = custom.AsByteArray();
            return Enumerable.Range(0, b.Length / 8).Select(i => new Vector2(BitConverter.ToSingle(b, 8 * i), BitConverter.ToSingle(b, 8 * i + 4))).ToArray();
        }
        return arrays[(int)Mesh.ArrayType.TexUV].AsVector2Array();
    }

    /// <summary>Flags that keep a surface's CUSTOM formats and its bone count when it is made again.</summary>
    public static Mesh.ArrayFormat KeptFlags(Mesh.ArrayFormat format)
    {
        long keep = (long)Mesh.ArrayFormat.FlagUse8BoneWeights;
        for (int c = 0; c < 4; c++)
            keep |= (long)Mesh.ArrayFormat.FormatCustomMask << ((int)Mesh.ArrayFormat.FormatCustom0Shift + c * (int)Mesh.ArrayFormat.FormatCustomBits);
        return (Mesh.ArrayFormat)((long)format & keep);
    }

    private static ArrayMesh Split(ArrayMesh source, FrontSpec spec, Image mask)
    {
        var arrays = source.SurfaceGetArrays(0);
        var verts = arrays[(int)Mesh.ArrayType.Vertex].AsVector3Array();
        var uv = arrays[(int)Mesh.ArrayType.TexUV].AsVector2Array();
        var index = arrays[(int)Mesh.ArrayType.Index].AsInt32Array();
        if (uv.Length != verts.Length || index.Length < 3)
            return source;
        int mw = mask.GetWidth(), mh = mask.GetHeight();
        var front = new List<int>();
        var rest = new List<int>();
        for (int t = 0; t + 2 < index.Length; t += 3)
        {
            var mid = (uv[index[t]] + uv[index[t + 1]] + uv[index[t + 2]]) / 3f;
            int x = Math.Clamp((int)Math.Floor(mid.X * mw), 0, mw - 1), y = Math.Clamp((int)Math.Floor(mid.Y * mh), 0, mh - 1);
            (mask.GetPixel(x, y).R > 0.5f ? front : rest).AddRange([index[t], index[t + 1], index[t + 2]]);
        }
        if (front.Count == 0)
            return source;
        Vector2 Front(Vector3 p) => new(
            (float)(spec.Uv[0][0] * p.X + spec.Uv[0][1] * p.Y + spec.Uv[0][2] * p.Z + spec.Uv[0][3]),
            (float)(spec.Uv[1][0] * p.X + spec.Uv[1][1] * p.Y + spec.Uv[1][2] * p.Z + spec.Uv[1][3]));

        var result = new ArrayMesh { BlendShapeMode = source.BlendShapeMode };
        for (int b = 0; b < source.GetBlendShapeCount(); b++)
            result.AddBlendShape(source.GetBlendShapeName(b));
        var shapes = source.SurfaceGetBlendShapeArrays(0);
        var flags = KeptFlags(source.SurfaceGetFormat(0)) & ~(Mesh.ArrayFormat)((long)Mesh.ArrayFormat.FormatCustomMask << (int)Mesh.ArrayFormat.FormatCustom0Shift)
                    | (Mesh.ArrayFormat)((long)Mesh.ArrayCustomFormat.RgFloat << (int)Mesh.ArrayFormat.FormatCustom0Shift);
        int s = 0;
        foreach (var (tris, isFront) in new[] { (rest, false), (front, true) })
        {
            var used = tris.Distinct().Order().ToArray();
            var at = new Dictionary<int, int>(used.Length);
            for (int i = 0; i < used.Length; i++)
                at[used[i]] = i;
            var part = Subset(arrays, used, verts.Length);
            part[(int)Mesh.ArrayType.Index] = tris.Select(v => at[v]).ToArray();
            var headUv = new float[used.Length * 2];
            for (int i = 0; i < used.Length; i++)
                (headUv[2 * i], headUv[2 * i + 1]) = (uv[used[i]].X, uv[used[i]].Y);
            part[(int)Mesh.ArrayType.Custom0] = headUv;
            if (isFront)
                part[(int)Mesh.ArrayType.TexUV] = used.Select(v => Front(verts[v])).ToArray();
            var partShapes = new Godot.Collections.Array<Godot.Collections.Array>();
            foreach (var shape in shapes)
                partShapes.Add(Subset(shape, used, verts.Length));
            result.AddSurfaceFromArrays(source.SurfaceGetPrimitiveType(0), part, partShapes, flags: flags);
            result.SurfaceSetMaterial(s, source.SurfaceGetMaterial(0));
            result.SurfaceSetName(s, isFront ? "face" : source.SurfaceGetName(0));
            s++;
        }
        return result;
    }

    /// <summary>ARRAYS with each per-vertex array cut down to the vertices USED (of COUNT), in order.</summary>
    internal static Godot.Collections.Array Subset(Godot.Collections.Array arrays, int[] used, int count)
    {
        var part = new Godot.Collections.Array();
        part.Resize((int)Mesh.ArrayType.Max);
        for (int k = 0; k < (int)Mesh.ArrayType.Max && k < arrays.Count; k++)
        {
            if (k == (int)Mesh.ArrayType.Index)
                continue;
            var a = arrays[k];
            part[k] = a.VariantType switch
            {
                Variant.Type.PackedVector3Array => (Variant)Pick(a.AsVector3Array(), used, count),
                Variant.Type.PackedVector2Array => (Variant)Pick(a.AsVector2Array(), used, count),
                Variant.Type.PackedColorArray => (Variant)Pick(a.AsColorArray(), used, count),
                Variant.Type.PackedFloat32Array => (Variant)Pick(a.AsFloat32Array(), used, count),
                Variant.Type.PackedInt32Array => (Variant)Pick(a.AsInt32Array(), used, count),
                Variant.Type.PackedByteArray => (Variant)Pick(a.AsByteArray(), used, count),
                _ => a,
            };
        }
        return part;
    }

    /// <summary>The elements of the vertices USED, each vertex's share of SOURCE being its length over COUNT.</summary>
    private static T[] Pick<T>(T[] source, int[] used, int count)
    {
        int per = source.Length / count;
        var result = new T[used.Length * per];
        for (int i = 0; i < used.Length; i++)
            Array.Copy(source, used[i] * per, result, i * per, per);
        return result;
    }
}
