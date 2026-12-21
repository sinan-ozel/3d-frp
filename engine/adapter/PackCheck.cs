using System.Collections.Generic;
using System.IO;
using System.Linq;

namespace NpcWorld.Adapter;

/// <summary>
/// Group names across packs (docs/folder_structure.md, Mods). Same rules as
/// tools/importers/packcheck.py (./run packcheck), which the self-test covers.
///
/// Errors: two packs define the same group; a pack extends a group no pack defines; an extending
/// pack has a part (category/name, extensions dropped) the defining pack already has, without
/// listing it under replaces: in its pack.yaml. These keep NPC files' short names unambiguous. Also a
/// garment whose slots, looks or files are wrong (docs/formats/garments.md).
/// </summary>
public static class PackCheck
{
    /// <summary>Error messages; empty when the packs agree. repoRoot holds packs/, mods/, games/.</summary>
    public static List<string> Run(string repoRoot)
    {
        var g = Groups.Scan(repoRoot);
        var errors = new List<string>();
        foreach (var (name, folders) in g.Defined)
            if (folders.Count > 1)
                errors.Add($"group '{name}' is defined by more than one pack " +
                           $"({string.Join(", ", folders.Select(g.Rel))}). Rename one, " +
                           "or remove its reference/ and skeleton/ so that it extends the other.");
        foreach (var name in g.Defined.Keys)
            foreach (var folder in g.Defined[name].Concat(g.Extended.GetValueOrDefault(name) ?? []))
                errors.AddRange(Garments(g, name, folder));
        foreach (var (name, folders) in g.Extended)
        {
            if (!g.Defined.TryGetValue(name, out var owners))
            {
                foreach (var f in folders)
                    errors.Add($"{g.Rel(f)} extends group '{name}', which no pack defines " +
                               $"(no pack has groups/{name}/reference/ or skeleton/).");
                continue;
            }
            var owner = owners[0];
            var ownerPack = Path.GetFileName(Pack(owner));
            var theirs = Parts(owner);
            foreach (var f in folders)
            {
                var pack = Pack(f);
                var allowed = g.ReplacedBy.GetValueOrDefault(pack) ?? [];
                foreach (var part in Parts(f).Intersect(theirs).Order())
                {
                    var old = $"{ownerPack}/groups/{name}/{part}";
                    if (!allowed.Contains(old))
                        errors.Add($"{g.Rel(f)}/{part} has the same ID as {old}. Give it another " +
                                   $"name, or list it under replaces: in {Path.GetFileName(pack)}/pack.yaml.");
                }
            }
        }
        return errors;
    }

    private static IEnumerable<string> Garments(Groups g, string group, string folder)
    {
        var garments = Path.Combine(folder, "garments");
        if (!Directory.Exists(garments))
            yield break;
        var slots = Garment.SlotsOf(g, group);
        foreach (var garment in Directory.GetDirectories(garments).Order())
        {
            var looks = Garment.Looks(garment).ToList();
            if (looks.Count == 0)
                yield return $"{g.Rel(garment)} has no look, such as {Path.GetFileName(garment)}.yaml with a label and a texture";
            foreach (var look in looks)
            {
                string? error = null;
                try { Garment.Read(garment, look, slots, group); }
                catch (InvalidDataException e) { error = e.Message; }
                if (error is not null)
                    yield return $"{g.Rel(garments)}: {error}";
            }
        }
    }

    private static string Pack(string groupFolder) => Path.GetDirectoryName(Path.GetDirectoryName(groupFolder))!;

    /// <summary>The part IDs in a group folder, relative to it: category/name.</summary>
    private static HashSet<string> Parts(string group)
    {
        var parts = new HashSet<string>();
        foreach (var cat in Directory.GetDirectories(group))
        {
            var c = Path.GetFileName(cat);
            if (Groups.DefiningFolders.Contains(c)) continue;
            foreach (var e in Directory.GetFileSystemEntries(cat).Select(Path.GetFileName))
                if (e != "provenance.yaml" && e != "README.md" && !e!.Contains("LICENSE"))
                    parts.Add($"{c}/{e.Split('.')[0]}");
        }
        return parts;
    }
}
