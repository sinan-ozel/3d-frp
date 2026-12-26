using System;
using System.IO;
using System.Linq;
using Godot;

namespace NpcWorld.Adapter;

/// <summary>
/// Skin detail (docs/high_res_textures.md, step 3): a small normal map of skin's fine relief,
/// packs/core/details/skin.normal.png (tools/testbed_assets/details.py), repeated over the body and the
/// head, so they hold up close to the camera at almost no memory cost. Godot's detail maps
/// (BaseMaterial3D.DetailEnabled) read it through a second set of UVs, a copy of the first, tiled so that
/// one repeat covers <see cref="TileMm"/> of skin: how many repeats that is, the mesh's own size in its
/// texture tells. Only surfaces with no normal map of their own get it, since the detail stands in
/// for theirs. On by default; the viewer's --no-detail turns it off.
/// </summary>
public static class Detail
{
    public static bool On { get; set; } = true;

    /// <summary>The normal map's strength (BaseMaterial3D.NormalScale).</summary>
    public static float Strength { get; set; } = 1.0f;

    public const float TileMm = 40f;                       // as tools/testbed_assets/details.py draws it
    private const string SkinMap = "packs/core/details/skin.normal.png";

    /// <summary>Lays the skin detail over ROOT's meshes, as textured: call it after their textures are set.</summary>
    public static void Apply(AssetLoader loader, Node3D root)
    {
        if (!On)
            return;
        var map = loader.Texture(Path.Combine(loader.RepoRoot, SkinMap));
        if (map is null)
        {
            GD.PushWarning($"{SkinMap} is missing: no skin detail. Make it with tools/testbed_assets/details.py.");
            On = false;
            return;
        }
        foreach (var mi in AssetLoader.Walk(root).OfType<MeshInstance3D>())
        {
            if (mi.Mesh is not ArrayMesh mesh)
                continue;
            var wanted = Enumerable.Range(0, mesh.GetSurfaceCount())
                .Where(i => mi.GetSurfaceOverrideMaterial(i) is BaseMaterial3D m && m.NormalTexture is null
                            && m.Transparency is BaseMaterial3D.TransparencyEnum.Disabled or BaseMaterial3D.TransparencyEnum.AlphaScissor
                            && m.AlbedoTexture is not null)
                .ToList();
            if (wanted.Count == 0)
                continue;
            var looks = Enumerable.Range(0, mesh.GetSurfaceCount()).Select(mi.GetSurfaceOverrideMaterial).ToArray();
            var tiled = loader.Cache.Share("uv2 " + mesh.GetInstanceId(), () => WithUv2(mesh));
            mi.Mesh = tiled;
            for (int i = 0; i < looks.Length; i++)
                mi.SetSurfaceOverrideMaterial(i, looks[i]);
            foreach (int i in wanted)
            {
                var mat = (BaseMaterial3D)looks[i];
                var size = mat.AlbedoTexture.GetSize();
                float perMetre = PixelsPerMetre(mesh, i, size);
                if (perMetre <= 0)
                    continue;
                float repeat = 1f / (perMetre * TileMm / 1000f);            // repeats per pixel of the texture
                mat.DetailEnabled = true;
                mat.DetailUVLayer = BaseMaterial3D.DetailUV.UV2;
                mat.DetailBlendMode = BaseMaterial3D.BlendModeEnum.Mul;      // times white: the albedo stays as it is
                mat.DetailAlbedo = White ??= MakeWhite();
                mat.DetailNormal = map;
                mat.NormalEnabled = true;
                mat.NormalScale = Strength;
                mat.UV2Scale = new Vector3(size.X * repeat, size.Y * repeat, 1f);
            }
        }
    }

    private static ImageTexture? White;

    private static ImageTexture MakeWhite()
    {
        var image = Image.CreateEmpty(4, 4, false, Image.Format.Rgba8);
        image.Fill(Colors.White);
        return ImageTexture.CreateFromImage(image);
    }

    /// <summary>The texture's pixels per metre of the surface: the root of its triangles' area in pixels
    /// over their area in metres.</summary>
    private static float PixelsPerMetre(ArrayMesh mesh, int surface, Vector2 size)
    {
        var arrays = mesh.SurfaceGetArrays(surface);
        var verts = arrays[(int)Mesh.ArrayType.Vertex].AsVector3Array();
        var uv = arrays[(int)Mesh.ArrayType.TexUV].AsVector2Array();
        var index = arrays[(int)Mesh.ArrayType.Index].AsInt32Array();
        if (uv.Length != verts.Length || index.Length < 3)
            return 0f;
        double world = 0, pixels = 0;
        for (int t = 0; t + 2 < index.Length; t += 3)
        {
            int a = index[t], b = index[t + 1], c = index[t + 2];
            world += (verts[b] - verts[a]).Cross(verts[c] - verts[a]).Length() / 2;
            var p = (uv[b] - uv[a]) * size;
            var q = (uv[c] - uv[a]) * size;
            pixels += Math.Abs(p.X * q.Y - p.Y * q.X) / 2;
        }
        return world > 0 ? (float)Math.Sqrt(pixels / world) : 0f;
    }

    /// <summary>MESH again, each surface with a second set of UVs, a copy of the first; its blend shapes
    /// kept.</summary>
    private static ArrayMesh WithUv2(ArrayMesh source)
    {
        var result = new ArrayMesh { BlendShapeMode = source.BlendShapeMode };
        for (int b = 0; b < source.GetBlendShapeCount(); b++)
            result.AddBlendShape(source.GetBlendShapeName(b));
        for (int s = 0; s < source.GetSurfaceCount(); s++)
        {
            var arrays = source.SurfaceGetArrays(s);
            if (arrays[(int)Mesh.ArrayType.TexUV].VariantType != Variant.Type.Nil)
                arrays[(int)Mesh.ArrayType.TexUV2] = arrays[(int)Mesh.ArrayType.TexUV];
            result.AddSurfaceFromArrays(source.SurfaceGetPrimitiveType(s), arrays, source.SurfaceGetBlendShapeArrays(s));
            result.SurfaceSetMaterial(s, source.SurfaceGetMaterial(s));
            result.SurfaceSetName(s, source.SurfaceGetName(s));
        }
        return result;
    }
}
