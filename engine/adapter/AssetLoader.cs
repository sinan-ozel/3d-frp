using System.Collections.Generic;
using System.IO;
using Godot;

namespace NpcWorld.Adapter;

/// <summary>
/// Loads cooked assets by ID and applies the folder conventions (docs/folder_structure.md):
/// texture.png and companion maps by file name, "-colonly" collision nodes, and lights.
/// </summary>
public sealed class AssetLoader
{
    private readonly string _packsRoot;

    public AssetLoader(string packsRoot) => _packsRoot = packsRoot;

    public string Folder(string id) => Path.Combine(_packsRoot, id.Replace('/', Path.DirectorySeparatorChar));

    /// <summary>Loads a static object folder: mesh.glb plus texture.png by convention.</summary>
    public Node3D LoadStatic(string id, string? variant = null, Color? tint = null)
    {
        var folder = Folder(id);
        var root = LoadGlb(Path.Combine(folder, "mesh.glb"));
        root.Name = id.Replace('/', '_');
        ApplyTextures(root, folder, variant, tint);
        return root;
    }

    public Node3D LoadGlb(string path)
    {
        if (!File.Exists(path))
            throw new FileNotFoundException($"Missing asset file: {path}");
        var doc = new GltfDocument();
        var state = new GltfState();
        var err = doc.AppendFromFile(path, state);
        if (err != Error.Ok)
            throw new IOException($"Could not load {path}: {err}");
        var scene = (Node3D)doc.GenerateScene(state);
        ApplyNodeConventions(scene);
        return scene;
    }

    /// <summary>Lumens that Godot light energy 1.0 stands for: about one 60 W incandescent bulb.</summary>
    public const float LumensPerEnergy = 800f;

    /// <summary>
    /// glTF point and spot lights are in candela, and Godot's importer copies that number into
    /// light energy unchanged. Convert through lumens (cd x 4 pi) so packs mean the same thing.
    /// </summary>
    public static float CandelaToEnergy(float candela) => candela * 4f * Mathf.Pi / LumensPerEnergy;

    private static void ApplyNodeConventions(Node3D root)
    {
        var colliders = new List<MeshInstance3D>();
        foreach (var node in Walk(root))
        {
            if (node is MeshInstance3D mi && mi.Name.ToString().EndsWith("-colonly"))
                colliders.Add(mi);
            else if (node is Light3D light)
            {
                light.ShadowEnabled = ReadExtra(light, "shadows", true);
                light.LightSize = ReadExtraFloat(light, "size", 0.05f);   // emitter radius in metres: soft shadows
                if (light is OmniLight3D or SpotLight3D)
                    light.LightEnergy = CandelaToEnergy(light.LightEnergy);
            }
        }
        foreach (var mi in colliders)
        {
            var body = new StaticBody3D { Name = mi.Name.ToString().Replace("-colonly", "_collision"), Transform = mi.Transform };
            body.AddChild(new CollisionShape3D { Shape = mi.Mesh.CreateConvexShape() });
            var parent = mi.GetParent();
            parent.AddChild(body);
            parent.RemoveChild(mi);
            mi.Free();
        }
    }

    private void ApplyTextures(Node3D root, string folder, string? variant, Color? tint)
    {
        var albedoFile = variant is null ? "texture.png" : $"texture_{variant}.png";
        var albedo = LoadTexture(folder, albedoFile);
        if (variant is not null && albedo is null)
            throw new FileNotFoundException($"variant '{variant}' needs {Path.Combine(folder, albedoFile)}");
        var normal = LoadTexture(folder, "normal.png");
        var roughness = LoadTexture(folder, "roughness.png");
        var ao = LoadTexture(folder, "ao.png");

        foreach (var node in Walk(root))
        {
            if (node is not MeshInstance3D mi || mi.Mesh is null)
                continue;
            for (int i = 0; i < mi.Mesh.GetSurfaceCount(); i++)
            {
                if (mi.GetActiveMaterial(i) is not BaseMaterial3D source || source.EmissionEnabled)
                    continue;                       // emissive surfaces keep their own look
                var mat = (BaseMaterial3D)source.Duplicate();
                if (albedo is not null && mat.AlbedoTexture is null)
                    mat.AlbedoTexture = albedo;
                if (normal is not null)
                {
                    mat.NormalEnabled = true;
                    mat.NormalTexture = normal;
                }
                if (roughness is not null)
                    mat.RoughnessTexture = roughness;
                if (ao is not null)
                {
                    mat.AOEnabled = true;
                    mat.AOTexture = ao;
                }
                if (tint is Color t)
                    mat.AlbedoColor *= t;
                mi.SetSurfaceOverrideMaterial(i, mat);
            }
        }
    }

    private static Texture2D? LoadTexture(string folder, string file)
    {
        var path = Path.Combine(folder, file);
        if (!File.Exists(path))
            return null;
        var image = Image.LoadFromFile(path);
        image.GenerateMipmaps();
        return ImageTexture.CreateFromImage(image);
    }

    private static bool ReadExtra(Node node, string key, bool fallback)
    {
        if (!node.HasMeta("extras"))
            return fallback;
        var extras = node.GetMeta("extras").AsGodotDictionary();
        return extras.ContainsKey(key) ? extras[key].AsBool() : fallback;
    }

    private static float ReadExtraFloat(Node node, string key, float fallback)
    {
        if (!node.HasMeta("extras"))
            return fallback;
        var extras = node.GetMeta("extras").AsGodotDictionary();
        return extras.ContainsKey(key) ? (float)extras[key].AsDouble() : fallback;
    }

    public static IEnumerable<Node> Walk(Node root)
    {
        yield return root;
        foreach (var child in root.GetChildren())
            foreach (var n in Walk(child))
                yield return n;
    }
}
