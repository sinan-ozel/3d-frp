using System.Collections.Generic;
using System.IO;
using System.Linq;
using YamlDotNet.Serialization;

namespace NpcWorld.Adapter;

/// <summary>
/// The character groups across all packs (docs/folder_structure.md, Groups and Mods), found by name.
/// A &lt;pack&gt;/groups/&lt;name&gt;/ folder with reference/ or skeleton/ defines the group; one without
/// either extends it. PackCheck makes sure a name has one definer and a part one owner, so an NPC
/// file can name its group and parts by short name: group: male_medium_humanoid_m, body: young_man.
/// </summary>
public sealed class Groups
{
    public static readonly string[] DefiningFolders = ["reference", "skeleton"];

    private readonly string _repoRoot;
    /// <summary>Group name to the group folders that define it (one when the packs are right).</summary>
    public SortedDictionary<string, List<string>> Defined { get; } = new();
    /// <summary>Group name to the group folders that extend it.</summary>
    public SortedDictionary<string, List<string>> Extended { get; } = new();
    /// <summary>Every pack's replaces: old ID to new ID.</summary>
    public Dictionary<string, string> Replaces { get; } = new();
    /// <summary>Pack folder to the old IDs its pack.yaml replaces.</summary>
    public Dictionary<string, HashSet<string>> ReplacedBy { get; } = new();

    private Groups(string repoRoot) => _repoRoot = repoRoot;

    /// <summary>Reads the packs under repoRoot: packs/*, mods/*, games/*/packs/*.</summary>
    public static Groups Scan(string repoRoot)
    {
        var g = new Groups(repoRoot);
        foreach (var pack in PackFolders(repoRoot))
        {
            var replaces = ReadReplaces(pack);
            g.ReplacedBy[pack] = replaces.Keys.ToHashSet();
            foreach (var (k, v) in replaces)
                g.Replaces[k] = v;
            var groups = Path.Combine(pack, "groups");
            if (!Directory.Exists(groups)) continue;
            foreach (var folder in Directory.GetDirectories(groups).Order())
            {
                var kind = DefiningFolders.Any(d => Directory.Exists(Path.Combine(folder, d))) ? g.Defined : g.Extended;
                var name = Path.GetFileName(folder);
                if (!kind.TryGetValue(name, out var list)) kind[name] = list = [];
                list.Add(folder);
            }
        }
        return g;
    }

    /// <summary>The folder of the pack that defines the group: its skeleton, reference and animations.</summary>
    public string Folder(string group) =>
        Defined.TryGetValue(group, out var f)
            ? f[0]
            : throw new InvalidDataException($"no pack defines the group '{group}' " +
                                             $"(known: {string.Join(", ", Defined.Keys)})");

    /// <summary>
    /// A part of the group by category and name, such as ("bodies", "ecorche"): the path of its
    /// folder, or of its file without the extension for textures (skins, faces, eyes). Looked up in
    /// the defining pack, then in the packs that extend the group, then through replaces:.
    /// </summary>
    public string Part(string group, string category, string name)
    {
        var searched = new List<string> { Folder(group) };
        if (Extended.TryGetValue(group, out var ext)) searched.AddRange(ext);
        foreach (var folder in searched)
        {
            var path = Path.Combine(folder, category, name);
            if (!Directory.Exists(path) && !File.Exists(path + ".png")) continue;
            var id = Id(path);
            return Replaces.TryGetValue(id, out var to)
                ? AssetPath(_repoRoot, to)
                : path;
        }
        throw new InvalidDataException($"the group '{group}' has no {category}/{name} " +
                                       $"(looked in {string.Join(", ", searched.Select(Rel))})");
    }

    /// <summary>Whether the group has a part of this category and name, in any pack.</summary>
    public bool Has(string group, string category, string name)
    {
        var searched = new List<string> { Folder(group) };
        if (Extended.TryGetValue(group, out var ext)) searched.AddRange(ext);
        return searched.Any(f => Directory.Exists(Path.Combine(f, category, name)) || File.Exists(Path.Combine(f, category, name) + ".png"));
    }

    /// <summary>The asset ID of a path inside a pack: pack/groups/... without the packs root.</summary>
    private string Id(string path)
    {
        var rel = Rel(path);
        foreach (var root in new[] { "packs/", "mods/" })
            if (rel.StartsWith(root)) return rel[root.Length..];
        var parts = rel.Split('/');                       // games/<game>/packs/<pack>/...
        return parts.Length > 3 && parts[0] == "games" ? string.Join("/", parts[3..]) : rel;
    }

    public string Rel(string path) => Path.GetRelativePath(_repoRoot, path).Replace('\\', '/');

    /// <summary>
    /// The path of an asset ID, whose first part is the pack's name, in whichever of packs/, mods/
    /// and games/*/packs/ has that pack; under packs/ if none does.
    /// </summary>
    public static string AssetPath(string root, string id)
    {
        var parts = id.Split('/');
        var pack = PackFolders(root).FirstOrDefault(p => Path.GetFileName(p) == parts[0])
                   ?? Path.Combine(root, "packs", parts[0]);
        return Path.Combine([pack, .. parts[1..]]);
    }

    /// <summary>The hair colours of every pack, &lt;pack&gt;/hair_colours/&lt;name&gt;.yaml (docs/formats/hair.md):
    /// name to file. PackCheck makes sure no name is in two packs.</summary>
    public SortedDictionary<string, string> HairColours() => Palette("hair_colours");

    /// <summary>A hair colour by name: its label and the colour the neutral picture is multiplied by.</summary>
    public (string Label, Godot.Color Colour) HairColour(string name) => Colour("hair_colours", "hair colour", name);

    /// <summary>The cloth colours of every pack, &lt;pack&gt;/cloth_colours/&lt;name&gt;.yaml, for overlays
    /// worn in a colour (docs/formats/garments.md, Overlays): name to file.</summary>
    public SortedDictionary<string, string> ClothColours() => Palette("cloth_colours");

    /// <summary>A cloth colour by name: its label and the colour the neutral picture is multiplied by.</summary>
    public (string Label, Godot.Color Colour) ClothColour(string name) => Colour("cloth_colours", "cloth colour", name);

    /// <summary>The folder of an eye by name, &lt;pack&gt;/eyes/&lt;name&gt;/ in any pack (docs/formats/eyes.md).</summary>
    public string EyeFolder(string name)
    {
        var found = new SortedDictionary<string, string>();
        foreach (var pack in PackFolders(_repoRoot))
        {
            var dir = Path.Combine(pack, "eyes");
            if (Directory.Exists(dir))
                foreach (var d in Directory.GetDirectories(dir).Order())
                    if (File.Exists(Path.Combine(d, EyeSurface.SpecFile)))
                        found.TryAdd(Path.GetFileName(d), d);
        }
        return found.TryGetValue(name, out var folder) ? folder
            : throw new InvalidDataException($"no pack has the eye '{name}' (known: {string.Join(", ", found.Keys)})");
    }

    private SortedDictionary<string, string> Palette(string folder)
    {
        var found = new SortedDictionary<string, string>();
        foreach (var pack in PackFolders(_repoRoot))
        {
            var dir = Path.Combine(pack, folder);
            if (Directory.Exists(dir))
                foreach (var f in Directory.GetFiles(dir, "*.yaml").Order())
                    found.TryAdd(Path.GetFileNameWithoutExtension(f), f);
        }
        return found;
    }

    private (string Label, Godot.Color Colour) Colour(string folder, string what, string name)
    {
        var all = Palette(folder);
        if (!all.TryGetValue(name, out var file))
            throw new InvalidDataException($"no pack has the {what} '{name}' (known: {string.Join(", ", all.Keys)})");
        var data = new DeserializerBuilder().Build().Deserialize<Dictionary<string, string>>(File.ReadAllText(file)) ?? [];
        var hex = data.GetValueOrDefault("colour") ?? "";
        if (!System.Text.RegularExpressions.Regex.IsMatch(hex, "^[0-9a-fA-F]{6}$"))
            throw new InvalidDataException($"{Rel(file)}: colour is six hex digits, such as \"8c4228\", not '{hex}'");
        return (data.GetValueOrDefault("label") ?? name, Godot.Color.FromHtml(hex));
    }

    private static IEnumerable<string> PackFolders(string root)
    {
        var roots = new List<string> { Path.Combine(root, "packs"), Path.Combine(root, "mods") };
        var games = Path.Combine(root, "games");
        if (Directory.Exists(games))
            roots.AddRange(Directory.GetDirectories(games).Order().Select(g => Path.Combine(g, "packs")));
        return roots.Where(Directory.Exists).SelectMany(r => Directory.GetDirectories(r).Order());
    }

    private static Dictionary<string, string> ReadReplaces(string pack)
    {
        var file = Path.Combine(pack, "pack.yaml");
        if (!File.Exists(file)) return [];
        var data = new DeserializerBuilder().Build().Deserialize<Dictionary<string, object>>(File.ReadAllText(file));
        return data?.GetValueOrDefault("replaces") is Dictionary<object, object> r
            ? r.ToDictionary(kv => kv.Key.ToString()!, kv => kv.Value.ToString()!)
            : [];
    }
}
