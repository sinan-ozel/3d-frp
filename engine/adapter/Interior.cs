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
    public string? Object { get; set; }
    public string? Npc { get; set; }
    public float[] At { get; set; } = [0, 0, 0];
    public float Facing { get; set; }
    public float[]? Tint { get; set; }
    public string? Variant { get; set; }
}

/// <summary>An interior: mesh.glb plus the static objects listed in placements.yaml.</summary>
public sealed class Interior
{
    public required Node3D Root { get; init; }
    public required IReadOnlyList<MeshInstance3D> ViewerWalls { get; init; }
    public required Vector3 Centre { get; init; }
    public required int PlacementCount { get; init; }

    private static readonly IDeserializer Yaml = new DeserializerBuilder()
        .WithNamingConvention(UnderscoredNamingConvention.Instance)
        .Build();

    public static Interior Load(AssetLoader loader, string id)
    {
        try
        {
            return Build(loader, id);
        }
        finally
        {
            loader.Release();
        }
    }

    private static Interior Build(AssetLoader loader, string id)
    {
        var folder = loader.Folder(id);
        var root = new Node3D { Name = id.Replace('/', '_') };

        var shell = loader.LoadGlb(Path.Combine(folder, "mesh.glb"));
        shell.Name = "mesh";
        root.AddChild(shell);
        var placed = new Node3D { Name = "placements" };
        root.AddChild(placed);

        var placementsFile = Path.Combine(folder, "placements.yaml");
        Dictionary<string, Placement> placements = [];
        if (File.Exists(placementsFile))
        {
            try
            {
                placements = Yaml.Deserialize<Dictionary<string, Placement>>(File.ReadAllText(placementsFile)) ?? [];
            }
            catch (YamlDotNet.Core.YamlException e)
            {
                var reason = (e.InnerException ?? e).Message;
                throw new InvalidDataException($"placements.yaml line {e.Start.Line}: {reason}", e);
            }
        }
        foreach (var (name, p) in placements)
        {
            if (string.IsNullOrWhiteSpace(p.Object) == string.IsNullOrWhiteSpace(p.Npc))
                throw new InvalidDataException($"placements.yaml: '{name}' needs exactly one of object or npc");
            if (p.At.Length != 3)
                throw new InvalidDataException($"placements.yaml: '{name}': at needs 3 numbers [x, y, z], got {p.At.Length}");
            if (p.Tint is { Length: not 3 })
                throw new InvalidDataException($"placements.yaml: '{name}': tint needs 3 numbers [r, g, b], got {p.Tint.Length}");
            Color? tint = p.Tint is { } t ? new Color(t[0], t[1], t[2]) : null;
            Node3D obj;
            try
            {
                obj = p.Npc is not null ? Adapter.Npc.Load(loader, p.Npc) : loader.LoadStatic(p.Object!, p.Variant, tint);
            }
            catch (IOException e)
            {
                throw new InvalidDataException($"placements.yaml: '{name}': {e.Message}", e);
            }
            obj.Name = name;
            obj.Position = new Vector3(p.At[0], p.At[1], p.At[2]);
            obj.RotationDegrees = new Vector3(0, p.Facing, 0);
            placed.AddChild(obj);
        }

        var walls = AssetLoader.Walk(shell).OfType<MeshInstance3D>()
            .Where(m => m.Name.ToString().StartsWith("viewer_")).ToList();
        var centre = walls.Count == 0 ? Vector3.Zero
            : walls.Aggregate(Vector3.Zero, (acc, w) => acc + w.Transform * w.GetAabb().GetCenter()) / walls.Count;
        return new Interior { Root = root, ViewerWalls = walls, Centre = centre, PlacementCount = placements.Count };
    }
}
