using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using Godot;
using YamlDotNet.Serialization;
using YamlDotNet.Serialization.NamingConventions;

namespace NpcWorld.Adapter;

/// <summary>One way to wear a garment: its mesh, slots, label and texture (docs/formats/garments.md).</summary>
public sealed record Garment(string Id, string Folder, IReadOnlyList<string> Slots, string Label, string Texture, bool Swing)
{
    private static readonly IDeserializer Yaml = new DeserializerBuilder()
        .WithNamingConvention(UnderscoredNamingConvention.Instance).IgnoreUnmatchedProperties().Build();

    /// <summary>The .yaml files in a garment's folder that are not looks.</summary>
    public static readonly string[] NotLooks = ["garment", "provenance"];

    private sealed class MeshFile { public List<string>? Slots { get; set; } public bool Swing { get; set; } }
    private sealed class LookFile { public string? Label { get; set; } public string? Texture { get; set; } }

    /// <summary>Reads garment/look, such as jeans/blue_jeans, from the group in whichever pack has it.</summary>
    public static Garment Load(Groups groups, string group, string id)
    {
        if (id.Split('/') is not [var name, var look])
            throw new InvalidDataException($"'{id}' is not a garment and a look, such as jeans/blue_jeans");
        return Read(groups.Part(group, "garments", name), look, SlotsOf(groups, group), group);
    }

    public static Garment Read(string folder, string look, IReadOnlyList<string> known, string group)
    {
        var name = Path.GetFileName(folder);
        var made = Parse<MeshFile>(Path.Combine(folder, "garment.yaml"));
        var slots = made?.Slots ?? [];
        if (slots.Count == 0)
            throw new InvalidDataException($"{name}/garment.yaml: no slots");
        foreach (var s in slots)
            if (!known.Contains(s))
                throw new InvalidDataException($"{name}/garment.yaml: the group '{group}' has no slot '{s}' " +
                                               $"(it has {string.Join(", ", known)})");
        var file = Path.Combine(folder, look + ".yaml");
        var spec = (NotLooks.Contains(look) ? null : Parse<LookFile>(file))
                   ?? throw new InvalidDataException($"the garment '{name}' has no look '{look}' " +
                                                     $"(it has {string.Join(", ", Looks(folder))})");
        var texture = Path.Combine(folder, "textures", spec.Texture ?? "");
        if (string.IsNullOrEmpty(spec.Texture) || !File.Exists(texture))
            throw new InvalidDataException($"{name}/{look}.yaml: " + (string.IsNullOrEmpty(spec.Texture) ? "no texture" : $"no file textures/{spec.Texture}"));
        if (!File.Exists(Path.Combine(folder, "mesh.glb")))
            throw new InvalidDataException($"the garment '{name}' has no mesh.glb");
        return new Garment($"{name}/{look}", folder, slots, spec.Label ?? look, Path.ChangeExtension(texture, null), made?.Swing ?? false);
    }

    public static IEnumerable<string> Looks(string folder) =>
        Directory.GetFiles(folder, "*.yaml").Select(f => Path.GetFileNameWithoutExtension(f)!).Except(NotLooks).Order();

    /// <summary>A group's slots: the list in its slots.yaml, or the default ones.</summary>
    public static IReadOnlyList<string> SlotsOf(Groups groups, string group) =>
        Parse<List<string>>(Path.Combine(groups.Folder(group), "slots.yaml")) ?? DefaultSlots;

    private static readonly List<string> DefaultSlots =
        ["feet", "legs", "thighs", "waist", "torso", "left_arm", "right_arm", "left_forearm", "right_forearm"];

    private static T? Parse<T>(string file) where T : class =>
        File.Exists(file) ? Yaml.Deserialize<T>(File.ReadAllText(file)) : null;
}

/// <summary>What someone wears. One garment per slot: an occupied slot takes nothing else.</summary>
public sealed class Outfit
{
    private readonly Dictionary<string, Garment> _bySlot = new();

    public IEnumerable<Garment> Garments => _bySlot.Values.Distinct();

    /// <summary>The garment worn in one of the slots this one needs, or null if it can be put on.</summary>
    public Garment? InTheWay(Garment g) =>
        g.Slots.Select(s => _bySlot.GetValueOrDefault(s)).FirstOrDefault(x => x is not null);

    /// <summary>Puts a garment on. Throws if a slot it needs is occupied: take that garment off first.</summary>
    public void Equip(Garment g)
    {
        if (InTheWay(g) is { } other)
            throw new InvalidDataException($"{g.Id} and {other.Id} both take the slot " +
                                           $"'{g.Slots.First(s => _bySlot.GetValueOrDefault(s) == other)}': only one can be worn");
        foreach (var s in g.Slots)
            _bySlot[s] = g;
    }

    public void Unequip(Garment g)
    {
        foreach (var s in g.Slots)
            if (_bySlot.GetValueOrDefault(s) == g)
                _bySlot.Remove(s);
    }
}

/// <summary>
/// The skin garments cover, so it cannot show through them. A garment's mesh.glb lists, in its
/// extras, the triangles of its body it hides and how far the skin under its edges moves inwards
/// (tools/importers/garment.py). Shoes list their sole too.
/// </summary>
public sealed class CoveredSkin
{
    private const float TuckStep = 0.0001f;
    private bool[]? _hidden;
    private float[]? _tuck;

    /// <summary>How far the soles of what is worn reach below the bare feet, in metres.</summary>
    public float Sole { get; private set; }

    /// <summary>Adds what a garment covers of the body of this name. False if it was made for another.</summary>
    public bool Add(Node garment, string body)
    {
        var extras = AssetLoader.Walk(garment).OfType<MeshInstance3D>().Where(m => m.HasMeta("extras"))
            .Select(m => m.GetMeta("extras").AsGodotDictionary()).FirstOrDefault(x => x.ContainsKey("hidden"));
        if (extras is null)
            return false;
        if (extras.ContainsKey("sole"))
            Sole = Mathf.Max(Sole, extras["sole"].AsSingle());
        if (extras["body"].AsString() != body)
            return false;
        var bits = Convert.FromBase64String(extras["hidden"].AsString());
        var tuck = Convert.FromBase64String(extras["tuck"].AsString());
        int triangles = extras["body_triangles"].AsInt32();
        _hidden ??= new bool[triangles];
        _tuck ??= new float[tuck.Length];
        if (_hidden.Length != triangles || _tuck.Length != tuck.Length)
            return false;
        for (int i = 0; i < triangles; i++)
            _hidden[i] |= (bits[i / 8] >> (i % 8) & 1) != 0;
        for (int i = 0; i < tuck.Length; i++)
            _tuck[i] = Mathf.Max(_tuck[i], tuck[i] * TuckStep);
        return true;
    }

    /// <summary>Takes the covered skin off the body's mesh. False if the mesh is not the one the
    /// garments were fitted to.</summary>
    public bool Apply(MeshInstance3D body)
    {
        if (_hidden is null || _tuck is null)
            return true;
        if (body.Mesh is not ArrayMesh { } source || source.GetSurfaceCount() != 1
            || source.SurfaceGetArrayLen(0) != _tuck.Length || source.SurfaceGetArrayIndexLen(0) != _hidden.Length * 3)
            return false;
        var arrays = source.SurfaceGetArrays(0);
        var index = arrays[(int)Mesh.ArrayType.Index].AsInt32Array();
        var verts = arrays[(int)Mesh.ArrayType.Vertex].AsVector3Array();
        var normals = arrays[(int)Mesh.ArrayType.Normal].AsVector3Array();
        var shapes = source.SurfaceGetBlendShapeArrays(0);
        bool relative = source.BlendShapeMode == Mesh.BlendShapeMode.Relative;
        foreach (var shape in shapes)
        {
            if (relative) break;                      // else the shapes hold whole positions, which move too
            var moved = shape[(int)Mesh.ArrayType.Vertex].AsVector3Array();
            for (int i = 0; i < moved.Length; i++)
                moved[i] -= normals[i] * _tuck[i];
            shape[(int)Mesh.ArrayType.Vertex] = moved;
        }
        for (int i = 0; i < verts.Length; i++)
            verts[i] -= normals[i] * _tuck[i];
        arrays[(int)Mesh.ArrayType.Vertex] = verts;
        arrays[(int)Mesh.ArrayType.Index] = index.Where((_, i) => !_hidden[i / 3]).ToArray();
        var result = new ArrayMesh { BlendShapeMode = source.BlendShapeMode };
        for (int b = 0; b < source.GetBlendShapeCount(); b++)
            result.AddBlendShape(source.GetBlendShapeName(b));
        result.AddSurfaceFromArrays(Mesh.PrimitiveType.Triangles, arrays, shapes);
        result.SurfaceSetMaterial(0, source.SurfaceGetMaterial(0));
        var look = body.GetSurfaceOverrideMaterial(0);
        body.Mesh = result;
        body.SetSurfaceOverrideMaterial(0, look);
        return true;
    }
}
