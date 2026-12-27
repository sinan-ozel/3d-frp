using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using Godot;
using YamlDotNet.Serialization;
using YamlDotNet.Serialization.NamingConventions;

namespace NpcWorld.Adapter;

/// <summary>
/// Gives a head's eyeballs a surface and a picture of their own (docs/formats/eyes.md): an eye from any
/// pack's eyes/&lt;name&gt;/, its iris.png about 1000 pixels across the iris where the head's own texture
/// has about 100.
///
/// The head keeps its eyeballs. The faces of the mesh whose three points hang on one eye bone (LeftEye or
/// RightEye) become a surface of their own, appended after the head's (FaceFront's) surfaces; its UVs are
/// made from the points, the eyeball seen from straight in front, its iris <see cref="EyeSpec.IrisSize"/>
/// of the eyeball's radius across. The right eye's picture is the left's mirrored. Every surface carries
/// the head's own UVs in CUSTOM0, as after FaceFront, for the lids' shading and the skin detail.
///
/// The eye's shader opens and closes the pupil (`pupil`, the pupil's radius over the iris's): it reads
/// the picture at a radius stretched so that the painted pupil's edge falls on the wanted one, and the
/// iris's outer edge stays put; the iris between is squeezed or drawn out as a real one is.
/// <see cref="NpcPupils"/> sets `pupil` from the light at the eyes. How it closes is the eye's `closes`:
/// circular, for now the only way.
/// </summary>
public static class EyeSurface
{
    public const string SpecFile = "eye.yaml", Picture = "iris.png";
    public const string Circular = "circular";

    private static readonly IDeserializer Yaml = new DeserializerBuilder()
        .WithNamingConvention(UnderscoredNamingConvention.Instance)
        .IgnoreUnmatchedProperties()
        .Build();

    /// <summary>An eye's eye.yaml (docs/formats/eyes.md).</summary>
    public sealed class EyeSpec
    {
        public string Label { get; set; } = "";
        /// <summary>The pupil's middle in the picture, 0 to 1 from its top left.</summary>
        public List<double> Centre { get; set; } = [0.5, 0.5];
        /// <summary>The iris's radius, as a share of the picture's width.</summary>
        public double Iris { get; set; }
        /// <summary>The painted pupil's radius, as a share of the picture's width.</summary>
        public double Pupil { get; set; }
        /// <summary>How the pupil narrows: circular (the iris narrows evenly all round).</summary>
        public string Closes { get; set; } = Circular;
        /// <summary>The pupil's radius over the iris's in the brightest light and in the darkest.</summary>
        public List<double> PupilRange { get; set; } = [0.2, 0.7];
        /// <summary>The iris's radius over the eyeball's, on the head.</summary>
        public double IrisSize { get; set; } = 0.47;
    }

    public static EyeSpec Load(string folder)
    {
        var file = Path.Combine(folder, SpecFile);
        var spec = Yaml.Deserialize<EyeSpec>(File.ReadAllText(file)) ?? throw new InvalidDataException($"{file} is empty");
        if (spec.Closes != Circular)
            throw new InvalidDataException($"{file}: closes: {spec.Closes}; only {Circular} is made so far");
        if (spec.Centre.Count != 2 || spec.Iris <= 0 || spec.Pupil <= 0 || spec.Pupil >= spec.Iris)
            throw new InvalidDataException($"{file}: centre is two numbers, and 0 < pupil < iris");
        if (spec.PupilRange.Count != 2 || spec.PupilRange[0] <= 0 || spec.PupilRange[0] >= spec.PupilRange[1] || spec.PupilRange[1] >= 1)
            throw new InvalidDataException($"{file}: pupil_range is two numbers, 0 < brightest < darkest < 1");
        return spec;
    }

    /// <summary>Splits HEAD's eyeballs off and textures them with the eye in FOLDER. The eyes' material (one
    /// per NPC: its `pupil` is the NPC's own) and what was done, for the log; null if the head has no eye bones.</summary>
    public static (ShaderMaterial Material, string Log)? Apply(AssetLoader loader, Node3D head, string folder, EyeSpec spec)
    {
        var skeleton = AssetLoader.Walk(head).OfType<Skeleton3D>().FirstOrDefault();
        if (skeleton is null)
            return null;
        int left = skeleton.FindBone("LeftEye"), right = skeleton.FindBone("RightEye");
        if (left < 0 || right < 0)
            return null;
        var picture = loader.Texture(Path.Combine(folder, Picture))
                      ?? throw new InvalidDataException($"{folder}: no {Picture}");
        var material = new ShaderMaterial { Shader = Shader ??= new Shader { Code = Code } };
        material.SetShaderParameter("iris_tex", picture);
        material.SetShaderParameter("centre", new Vector2((float)spec.Centre[0], (float)spec.Centre[1]));
        material.SetShaderParameter("iris", (float)spec.Iris);
        material.SetShaderParameter("pupil_tex", (float)(spec.Pupil / spec.Iris));
        material.SetShaderParameter("pupil", (float)((spec.PupilRange[0] + spec.PupilRange[1]) / 2));
        var done = new List<string>();
        foreach (var mi in AssetLoader.Walk(head).OfType<MeshInstance3D>())
        {
            if (mi.Mesh is not ArrayMesh mesh || mi.Skin is null)
                continue;
            var looks = Enumerable.Range(0, mesh.GetSurfaceCount()).Select(s => mi.GetSurfaceOverrideMaterial(s) ?? mesh.SurfaceGetMaterial(s)).ToArray();
            var key = $"eyes {mesh.GetInstanceId()} {spec.Iris} {spec.Centre[0]} {spec.Centre[1]} {spec.IrisSize}";
            var split = loader.Cache.Share(key, () => Split(mesh, mi.Skin, skeleton, left, right, spec));
            if (split.GetSurfaceCount() == mesh.GetSurfaceCount())
                continue;
            mi.Mesh = split;
            mi.SetMeta(FaceFront.SplitMeta, true);
            for (int s = 0; s < looks.Length; s++)
                mi.SetSurfaceOverrideMaterial(s, looks[s]);
            for (int s = looks.Length; s < split.GetSurfaceCount(); s++)
                mi.SetSurfaceOverrideMaterial(s, material);
            done.Add($"eyes {Path.GetFileName(folder)} on a surface of their own ({picture.GetWidth()} x {picture.GetHeight()})");
        }
        return done.Count > 0 ? (material, string.Join("; ", done)) : null;
    }

    /// <summary>Per point of a surface: 1 on the left eye, 2 on the right, 0 elsewhere, by its weights.</summary>
    private static byte[] Sides(Godot.Collections.Array arrays, int count, Skin skin, Skeleton3D skeleton, int left, int right)
    {
        var bind = new int[skin.GetBindCount()];
        for (int i = 0; i < bind.Length; i++)
            bind[i] = skin.GetBindBone(i) is var b && b >= 0 ? b : skeleton.FindBone(skin.GetBindName(i));
        var bones = arrays[(int)Mesh.ArrayType.Bones].AsInt32Array();
        var weights = arrays[(int)Mesh.ArrayType.Weights].AsFloat32Array();
        int per = count > 0 ? bones.Length / count : 0;
        var side = new byte[count];
        for (int v = 0; v < count && per > 0; v++)
        {
            float l = 0, r = 0;
            for (int k = 0; k < per; k++)
            {
                int j = bones[v * per + k];
                int bone = j >= 0 && j < bind.Length ? bind[j] : -1;
                if (bone == left) l += weights[v * per + k];
                else if (bone == right) r += weights[v * per + k];
            }
            side[v] = (byte)(l > EyeShare ? 1 : r > EyeShare ? 2 : 0);
        }
        return side;
    }

    private const float EyeShare = 0.45f;          // as tools/importers/sliders.py's EYE_SHARE: a point on its eye

    private static ArrayMesh Split(ArrayMesh source, Skin skin, Skeleton3D skeleton, int left, int right, EyeSpec spec)
    {
        var centres = new[] { Vector3.Zero, skeleton.GetBoneGlobalRest(left).Origin, skeleton.GetBoneGlobalRest(right).Origin };
        var pieces = new List<(int Surface, List<int> Tris, bool Eye)>();
        var sides = new List<byte[]>();
        var reach = new float[3];                      // each eyeball's radius: its farthest point from its bone
        for (int s = 0; s < source.GetSurfaceCount(); s++)
        {
            var arrays = source.SurfaceGetArrays(s);
            var verts = arrays[(int)Mesh.ArrayType.Vertex].AsVector3Array();
            var index = arrays[(int)Mesh.ArrayType.Index].AsInt32Array();
            var side = arrays[(int)Mesh.ArrayType.Bones].VariantType == Variant.Type.Nil ? new byte[verts.Length]
                     : Sides(arrays, verts.Length, skin, skeleton, left, right);
            sides.Add(side);
            var rest = new List<int>();
            var eye = new List<int>();
            for (int t = 0; t + 2 < index.Length; t += 3)
            {
                int a = index[t], b = index[t + 1], c = index[t + 2];
                bool onEye = side[a] != 0 && side[a] == side[b] && side[a] == side[c];
                (onEye ? eye : rest).AddRange([a, b, c]);
                if (onEye)
                    foreach (int v in new[] { a, b, c })
                        reach[side[v]] = Math.Max(reach[side[v]], (verts[v] - centres[side[v]]).Length());
            }
            pieces.Add((s, rest, false));
            if (eye.Count > 0)
                pieces.Add((s, eye, true));
        }
        if (!pieces.Any(p => p.Eye))
            return source;
        if (reach[1] is < 0.008f or > 0.025f || reach[2] is < 0.008f or > 0.025f)
            GD.PushWarning($"eyeballs {reach[1] * 1000:0.0} and {reach[2] * 1000:0.0} mm from their bones: are the eye bones at their middles?");
        // the head's surfaces first, in their order (FaceFront's indices stay), then the eyes'
        pieces = [.. pieces.Where(p => !p.Eye), .. pieces.Where(p => p.Eye)];

        var result = new ArrayMesh { BlendShapeMode = source.BlendShapeMode };
        for (int b = 0; b < source.GetBlendShapeCount(); b++)
            result.AddBlendShape(source.GetBlendShapeName(b));
        var custom0 = (Mesh.ArrayFormat)((long)Mesh.ArrayFormat.FormatCustomMask << (int)Mesh.ArrayFormat.FormatCustom0Shift);
        var rgFloat = (Mesh.ArrayFormat)((long)Mesh.ArrayCustomFormat.RgFloat << (int)Mesh.ArrayFormat.FormatCustom0Shift);
        Vector2 centre = new((float)spec.Centre[0], (float)spec.Centre[1]);
        int n = 0;
        foreach (var (s, tris, isEye) in pieces)
        {
            var arrays = source.SurfaceGetArrays(s);
            var verts = arrays[(int)Mesh.ArrayType.Vertex].AsVector3Array();
            var headUv = FaceFront.HeadUv(source, s);
            var used = tris.Distinct().Order().ToArray();
            var at = new Dictionary<int, int>(used.Length);
            for (int i = 0; i < used.Length; i++)
                at[used[i]] = i;
            var part = FaceFront.Subset(arrays, used, verts.Length);
            part[(int)Mesh.ArrayType.Index] = tris.Select(v => at[v]).ToArray();
            var own = new float[used.Length * 2];
            for (int i = 0; i < used.Length; i++)
                (own[2 * i], own[2 * i + 1]) = (headUv[used[i]].X, headUv[used[i]].Y);
            part[(int)Mesh.ArrayType.Custom0] = own;
            if (isEye)
            {
                part[(int)Mesh.ArrayType.TexUV] = used.Select(v => EyeUv(verts[v], sides[s][v], centres, reach, centre, spec)).ToArray();
                part[(int)Mesh.ArrayType.Normal] = used.Select(v => Dome(verts[v], centres[sides[s][v]])).ToArray();
            }
            var shapes = new Godot.Collections.Array<Godot.Collections.Array>();
            foreach (var shape in source.SurfaceGetBlendShapeArrays(s))
            {
                var cut = FaceFront.Subset(shape, used, verts.Length);
                if (isEye && cut[(int)Mesh.ArrayType.Normal].VariantType != Variant.Type.Nil)
                {
                    // a shape holds the points where it moves them: their normals the dome's from there too
                    var moved = cut[(int)Mesh.ArrayType.Vertex].AsVector3Array();
                    cut[(int)Mesh.ArrayType.Normal] = used.Select((v, i) => Dome(moved[i], centres[sides[s][v]])).ToArray();
                }
                shapes.Add(cut);
            }
            var flags = FaceFront.KeptFlags(source.SurfaceGetFormat(s)) & ~custom0 | rgFloat;
            result.AddSurfaceFromArrays(source.SurfaceGetPrimitiveType(s), part, shapes, flags: flags);
            result.SurfaceSetMaterial(n, source.SurfaceGetMaterial(s));
            result.SurfaceSetName(n, isEye ? "eyes" : source.SurfaceGetName(s));
            n++;
        }
        return result;
    }

    /// <summary>The normal at P of a smooth ball round the eye's middle. The head's eyeballs have the iris
    /// sunk in as a dish (2.4 mm deep, normals tilted up to 30 degrees), with no cornea over it, so a lamp's
    /// highlight spread over the dish as a large ragged patch. With the ball's normals the eye shines as if a
    /// cornea covered the iris: one small round highlight (docs/formats/eyes.md).</summary>
    private static Vector3 Dome(Vector3 p, Vector3 middle) =>
        (p - middle).LengthSquared() > 1e-12f ? (p - middle).Normalized() : Vector3.Back;

    /// <summary>The picture's UV for a point P of the eyeball on SIDE: seen from straight in front (+Z), the
    /// iris IrisSize of the eyeball's radius across; the right eye mirrored. Points on the eyeball's back half
    /// go to its rim, which the lids and the head hide.</summary>
    private static Vector2 EyeUv(Vector3 p, byte side, Vector3[] centres, float[] reach, Vector2 centre, EyeSpec spec)
    {
        var d = p - centres[side];
        var flat = new Vector2(d.X, d.Y);
        if (d.Z < 0 && flat.Length() > 1e-6f)
            flat = flat.Normalized() * reach[side];
        float iris = (float)spec.IrisSize * reach[side];
        float mirror = side == 2 ? -1f : 1f;
        var uv = centre + new Vector2(mirror * flat.X, -flat.Y) / iris * (float)spec.Iris;
        return uv.Clamp(Vector2.Zero, Vector2.One);
    }

    private static Shader? Shader;

    private const string Code = """
        shader_type spatial;
        render_mode cull_back;
        // docs/formats/eyes.md: the picture read at a radius stretched so that its painted pupil's edge
        // (pupil_tex, over the iris's radius) falls on the wanted one (pupil); the iris's edge stays put
        uniform sampler2D iris_tex : source_color, filter_linear_mipmap_anisotropic, repeat_disable;
        uniform vec2 centre;
        uniform float iris;
        uniform float pupil_tex;
        uniform float pupil = 0.45;

        void fragment() {
            vec2 d = UV - centre;
            float r = length(d) / iris;
            vec2 uv = UV;
            if (r < 1.0) {
                float p = clamp(pupil, 0.02, 0.95);
                float rs = r < p ? r * pupil_tex / p : pupil_tex + (r - p) * (1.0 - pupil_tex) / (1.0 - p);
                uv = centre + d * (rs / max(r, 1e-5));
            }
            ALBEDO = textureGrad(iris_tex, uv, dFdx(UV), dFdy(UV)).rgb;
            ROUGHNESS = 0.4;
            SPECULAR = 0.35;
            CLEARCOAT = 0.35;                 // the wet cornea: a small sharp highlight over the iris
            CLEARCOAT_ROUGHNESS = 0.15;
        }
        """;
}
