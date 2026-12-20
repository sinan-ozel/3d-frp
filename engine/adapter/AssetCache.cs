using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Security.Cryptography;
using Godot;

namespace NpcWorld.Adapter;

/// <summary>
/// What is loaded already, so that NPCs and objects share it (docs/design.md, Shared assets).
///
/// Textures and clips are found by a hash of their files' content: the same picture in two groups is
/// one texture in memory. The cache does not keep them alive: when the last user goes, so do they.
/// A file that changes on disk has a new hash, so an edit in the packs is picked up.
/// </summary>
public sealed class AssetCache
{
    private readonly Dictionary<string, (DateTime Time, long Size, string Hash)> _hashes = new();
    private readonly Dictionary<string, WeakRef> _shared = new();

    /// <summary>The hash of a file's content, read again only when its time or size has changed.</summary>
    public string Hash(string file)
    {
        var info = new FileInfo(file);
        if (_hashes.TryGetValue(file, out var known) && known.Time == info.LastWriteTimeUtc && known.Size == info.Length)
            return known.Hash;
        using var stream = File.OpenRead(file);
        var hash = Convert.ToHexString(SHA256.HashData(stream));
        _hashes[file] = (info.LastWriteTimeUtc, info.Length, hash);
        return hash;
    }

    /// <summary>One hash for several files, in their order.</summary>
    public string Hash(IEnumerable<string> files) => string.Join("", files.Select(Hash)).Sha256Text();

    /// <summary>The resource made for this key if it is still in use, or a new one. Those who get it
    /// share it: change a copy, never the resource.</summary>
    public T Share<T>(string key, Func<T> make) where T : RefCounted
    {
        if (_shared.TryGetValue(key, out var known) && known.GetRef().Obj is T alive)
            return alive;
        foreach (var gone in _shared.Where(x => x.Value.GetRef().VariantType == Variant.Type.Nil).Select(x => x.Key).ToList())
            _shared.Remove(gone);
        var made = make();
        _shared[key] = GodotObject.WeakRef(made)!;
        return made;
    }
}
