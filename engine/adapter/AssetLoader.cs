using System.Collections.Generic;
using System.IO;
using System.Linq;
using Godot;

namespace NpcWorld.Adapter;

/// <summary>
/// Loads cooked assets by ID and applies the folder conventions (docs/folder_structure.md):
/// texture.png and companion maps by file name, "-colonly" collision nodes, and lights.
/// </summary>
public sealed class AssetLoader
{
    /// <summary>Block-compress every texture as it is loaded (docs/texture_memory.md, step 1): BC1, BC3 where
    /// it has see-through parts, BC5 for normal maps. On by default; the viewer's --no-compress turns it off.</summary>
    public static bool Compress { get; set; } = true;

    /// <summary>Compresses IMAGE (with its mipmaps) if <see cref="Compress"/> is on.</summary>
    public static void Squeeze(Image image, bool normalMap = false)
    {
        if (Compress && !image.IsCompressed())
            image.Compress(Image.CompressMode.S3Tc, normalMap ? Image.CompressSource.Normal : Image.CompressSource.Srgb);
    }

    public AssetLoader(string repoRoot) => RepoRoot = repoRoot;

    /// <summary>The repository root, which holds packs/, mods/ and games/.</summary>
    public string RepoRoot { get; }

    public string Folder(string id) => Groups.AssetPath(RepoRoot, id);

    /// <summary>Loads a static object folder: mesh.glb plus texture.png by convention.</summary>
    public Node3D LoadStatic(string id, string? variant = null, Color? tint = null)
    {
        var folder = Folder(id);
        var root = LoadGlb(Path.Combine(folder, "mesh.glb"));
        root.Name = id.Replace('/', '_');
        ApplyTextures(root, folder, variant, tint);
        return root;
    }

    public AssetCache Cache { get; } = new();

    private readonly Dictionary<string, Node3D> _scenes = new();

    /// <summary>
    /// The scene of a GLB file. Until <see cref="Release"/>, a file is read once: each call gives a copy
    /// of its nodes, with the same meshes and embedded textures. Skins are the copy's own, as an NPC's
    /// sliders change them.
    /// </summary>
    public Node3D LoadGlb(string path)
    {
        if (!_scenes.TryGetValue(path, out var scene))
            _scenes[path] = scene = ReadGlb(path);
        var copy = (Node3D)scene.Duplicate();
        foreach (var mesh in Walk(copy).OfType<MeshInstance3D>())
            if (mesh.Skin is not null)
                mesh.Skin = (Skin)mesh.Skin.Duplicate();
        return copy;
    }

    /// <summary>Forgets the scenes read so far. What is in use stays; the rest leaves the memory.
    /// Call it when a room is loaded.</summary>
    public void Release()
    {
        foreach (var scene in _scenes.Values)
            scene.Free();
        _scenes.Clear();
    }

    /// <summary>Reads a GLB file, for one use.</summary>
    public static Node3D ReadGlb(string path)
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
        // Mass on an object makes it a rigid body; its "-colonly" children become its shapes.
        foreach (var node in Walk(root).ToList())
            if (node != root && GodotObject.IsInstanceValid(node) && node is Node3D n && n.HasMeta("extras") && ReadExtraFloat(n, "mass", 0f) > 0f
                && !InsideRigidBody(n))
                MakeRigidBody(n);

        var colliders = new List<MeshInstance3D>();
        foreach (var node in Walk(root))
        {
            if (node is MeshInstance3D mi && mi.Name.ToString().EndsWith("-colonly"))
                colliders.Add(mi);
            else if (node is MeshInstance3D shadowless && shadowless.HasMeta("extras") && !ReadExtra(shadowless, "cast_shadow", true))
                shadowless.CastShadow = GeometryInstance3D.ShadowCastingSetting.Off;   // a lamp's own parts round its light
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

    /// <summary>
    /// Replaces <paramref name="node"/> with a RigidBody3D in the same place, holding the node.
    /// Extras: mass (kg), bounce (0..1), friction (0..1). Collision: the "-colonly" descendants
    /// (extra shape: sphere or box for an exact primitive, otherwise convex hull), or the convex
    /// hull of every visible mesh when there are none.
    /// </summary>
    private static void MakeRigidBody(Node3D node)
    {
        var name = node.Name;
        node.Name = "visual";
        var body = new RigidBody3D
        {
            Name = name,
            Transform = node.Transform,
            Mass = ReadExtraFloat(node, "mass", 1f),
            PhysicsMaterialOverride = new PhysicsMaterial
            {
                Bounce = ReadExtraFloat(node, "bounce", 0f),
                Friction = ReadExtraFloat(node, "friction", 1f),
            },
        };
        var parent = node.GetParent();
        parent.AddChild(body);
        parent.MoveChild(body, node.GetIndex());
        body.Owner = node.Owner;
        var owner = node.Owner;
        var subtree = Walk(node).ToList();
        foreach (var n in subtree)
            n.Owner = null;                     // moving a subtree with owners set warns
        parent.RemoveChild(node);
        node.Transform = Transform3D.Identity;
        body.AddChild(node);
        foreach (var n in subtree)
            n.Owner = owner;

        var meshes = Walk(node).OfType<MeshInstance3D>().ToList();
        var colliders = meshes.Where(m => m.Name.ToString().EndsWith("-colonly")).ToList();
        foreach (var mi in colliders.Count > 0 ? colliders : meshes)
        {
            var (shape, offset) = ShapeFor(mi);
            var cs = new CollisionShape3D { Name = mi.Name.ToString().Replace("-colonly", "_collision"), Shape = shape, Transform = RelativeTo(node, mi) * offset };
            body.AddChild(cs);
            cs.Owner = body.Owner;
        }
        foreach (var mi in colliders)
        {
            mi.GetParent().RemoveChild(mi);
            mi.Free();
        }
    }

    private static bool InsideRigidBody(Node node)
    {
        for (var n = node.GetParent(); n is not null; n = n.GetParent())
            if (n is RigidBody3D)
                return true;
        return false;
    }

    private static (Shape3D, Transform3D) ShapeFor(MeshInstance3D mi)
    {
        var aabb = mi.Mesh.GetAabb();
        var centre = new Transform3D(Basis.Identity, aabb.GetCenter());
        return ReadExtraString(mi, "shape") switch
        {
            "sphere" => (new SphereShape3D { Radius = aabb.Size[(int)aabb.Size.MaxAxisIndex()] / 2 }, centre),
            "box" => (new BoxShape3D { Size = aabb.Size }, centre),
            _ => (mi.Mesh.CreateConvexShape(), Transform3D.Identity),
        };
    }

    /// <summary>Transform of <paramref name="node"/> in <paramref name="ancestor"/>'s space, outside the scene tree.</summary>
    private static Transform3D RelativeTo(Node ancestor, Node3D node)
    {
        var t = Transform3D.Identity;
        for (Node? n = node; n is not null && n != ancestor; n = n.GetParent())
            if (n is Node3D n3)
                t = n3.Transform * t;
        return t;
    }

    private void ApplyTextures(Node3D root, string folder, string? variant, Color? tint)
    {
        var albedoFile = variant is null ? "texture.png" : $"texture_{variant}.png";
        var albedo = LoadTexture(folder, albedoFile);
        if (variant is not null && albedo is null)
            throw new FileNotFoundException($"variant '{variant}' needs {Path.Combine(folder, albedoFile)}");
        ApplyMaps(root, albedo, LoadTexture(folder, "normal.png"), LoadTexture(folder, "roughness.png"),
                  LoadTexture(folder, "ao.png"), tint);
    }

    /// <summary>
    /// A single-file texture asset, such as a skin, face or eye texture: ID path + ".png", with
    /// optional companions ".normal.png", ".roughness.png" and ".ao.png" beside it.
    /// </summary>
    public void ApplyTextureSet(Node3D root, string basePath, Color? tint = null)
    {
        var dir = Path.GetDirectoryName(basePath)!;
        var name = Path.GetFileName(basePath);
        var albedo = LoadTexture(dir, name + ".png")
                     ?? throw new FileNotFoundException($"Missing texture: {basePath}.png");
        ApplyMaps(root, albedo, LoadTexture(dir, name + ".normal.png"), LoadTexture(dir, name + ".roughness.png"),
                  LoadTexture(dir, name + ".ao.png"), tint);
    }

    private static void ApplyMaps(Node3D root, Texture2D? albedo, Texture2D? normal, Texture2D? roughness, Texture2D? ao, Color? tint)
    {
        // A texture with see-through parts (hair cards, eyebrows, lashes) cuts holes in the mesh.
        bool cutout = albedo is not null && albedo.HasMeta(SeeThrough);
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
                {
                    mat.AlbedoTexture = albedo;
                    if (cutout)
                    {
                        mat.Transparency = BaseMaterial3D.TransparencyEnum.AlphaScissor;
                        mat.AlphaScissorThreshold = 0.4f;
                        mat.CullMode = BaseMaterial3D.CullModeEnum.Disabled;
                    }
                }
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

    private const string SeeThrough = "see_through";          // on a texture with see-through parts

    /// <summary>A texture file, shared with every other user of the same file. Null if there is none.</summary>
    public Texture2D? Texture(string path) => LoadTexture(Path.GetDirectoryName(path)!, Path.GetFileName(path));

    private Texture2D? LoadTexture(string folder, string file)
    {
        var path = Path.Combine(folder, file);
        if (!File.Exists(path))
            return null;
        return Cache.Share("texture " + Cache.Hash(path), () =>
        {
            var image = Image.LoadFromFile(path);
            bool seeThrough = image.DetectAlpha() != Image.AlphaMode.None;
            image.GenerateMipmaps();
            Squeeze(image, file.EndsWith("normal.png"));
            var texture = ImageTexture.CreateFromImage(image);
            if (seeThrough)
                texture.SetMeta(SeeThrough, true);
            return texture;
        });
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

    private static string? ReadExtraString(Node node, string key)
    {
        if (!node.HasMeta("extras"))
            return null;
        var extras = node.GetMeta("extras").AsGodotDictionary();
        return extras.ContainsKey(key) ? extras[key].AsString() : null;
    }

    public static IEnumerable<Node> Walk(Node root)
    {
        yield return root;
        foreach (var child in root.GetChildren())
            foreach (var n in Walk(child))
                yield return n;
    }
}
