using System.Collections.Generic;
using System.IO;
using System.Linq;
using Godot;
using YamlDotNet.Serialization;
using YamlDotNet.Serialization.NamingConventions;

namespace NpcWorld.Adapter;

/// <summary>One entry in an interior's placements.yaml.</summary>
public sealed class Placement
{
    public string Object { get; set; } = "";
    public float[] At { get; set; } = [0, 0, 0];
    public float Facing { get; set; }
    public float[]? Tint { get; set; }
    public string? Variant { get; set; }
}

/// <summary>An interior: shell.glb plus the static objects listed in placements.yaml.</summary>
public sealed class Interior
{
    public required Node3D Root { get; init; }
    public required IReadOnlyList<MeshInstance3D> ViewerWalls { get; init; }
    public required Vector3 Centre { get; init; }

    private static readonly IDeserializer Yaml = new DeserializerBuilder()
        .WithNamingConvention(UnderscoredNamingConvention.Instance)
        .Build();

    public static Interior Load(AssetLoader loader, string id)
    {
        var folder = loader.Folder(id);
        var root = new Node3D { Name = id.Replace('/', '_') };

        var shell = loader.LoadGlb(Path.Combine(folder, "shell.glb"));
        shell.Name = "shell";
        root.AddChild(shell);

        var placementsFile = Path.Combine(folder, "placements.yaml");
        var placements = File.Exists(placementsFile)
            ? Yaml.Deserialize<Dictionary<string, Placement>>(File.ReadAllText(placementsFile)) ?? []
            : [];
        foreach (var (name, p) in placements)
        {
            Color? tint = p.Tint is { Length: 3 } t ? new Color(t[0], t[1], t[2]) : null;
            var obj = loader.LoadStatic(p.Object, p.Variant, tint);
            obj.Name = name;
            obj.Position = new Vector3(p.At[0], p.At[1], p.At[2]);
            obj.RotationDegrees = new Vector3(0, p.Facing, 0);
            root.AddChild(obj);
        }

        var walls = AssetLoader.Walk(shell).OfType<MeshInstance3D>()
            .Where(m => m.Name.ToString().StartsWith("viewer_")).ToList();
        var centre = walls.Count == 0 ? Vector3.Zero
            : walls.Aggregate(Vector3.Zero, (acc, w) => acc + w.Transform * w.GetAabb().GetCenter()) / walls.Count;
        return new Interior { Root = root, ViewerWalls = walls, Centre = centre };
    }
}
