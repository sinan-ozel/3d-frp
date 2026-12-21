using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Linq;
using Godot;

namespace NpcWorld.Adapter;

/// <summary>
/// Works out, when an NPC is loaded, which skin a garment covers on a body it was not fitted to
/// (docs/formats/garments.md, Covered skin; docs/formats/body_contract.md). The same test as the
/// import (tools/importers/garment.py, covered_skin), with rays instead of cloth samples: a point of
/// skin is covered if the cloth is just over it, straight out of the skin, at rest, at each slider's
/// end, and with all at 1 and all at -1 together. Skin the garment's author hid (a MakeHuman
/// garment's toes in a shoe) is carried over from the body the garment was fitted to, by nearest
/// point. Results are kept for each body and garment, so the next NPC with both gets them at once.
/// </summary>
public static class CoverFit
{
    // As in tools/importers/garment.py.
    private const float Over = 0.03f, Under = 0.015f;
    private const float Fold = 0.04f, FoldOver = 0.08f;
    private const int FoldVerts = 400;
    private const float Margin = 0.012f, LookIn = 3f;
    private const float Tuck = 0.004f, Below = 0.002f, TuckMax = 0.02f;
    private const float Facing = 0.3f;
    private const float Carried = 0.03f;           // metres a point may be from the fitted body and still take its hidden skin
    private const string Less = "_minus";

    private static readonly Dictionary<(string, string), (bool[] Hidden, float[] Tuck)> Done = new();

    /// <summary>For testing: NPC_COVER_AT_LOAD=1 works out the covered skin on every body, the fitted
    /// one too, to compare with what the import found.</summary>
    public static readonly bool Always = System.Environment.GetEnvironmentVariable("NPC_COVER_AT_LOAD") == "1";

    /// <summary>A mesh's corners, triangles and shape keys (position changes at 1), all surfaces as one.</summary>
    private sealed class Shape
    {
        public Vector3[] V = [];
        public int[] F = [];
        public Dictionary<string, Vector3[]> Keys = new();

        public static Shape Of(IEnumerable<MeshInstance3D> meshes)
        {
            var v = new List<Vector3>();
            var f = new List<int>();
            var keys = new Dictionary<string, List<Vector3>>();
            foreach (var mi in meshes)
            {
                if (mi.Mesh is not ArrayMesh m)
                    continue;
                for (int s = 0; s < m.GetSurfaceCount(); s++)
                {
                    var arrays = m.SurfaceGetArrays(s);
                    var pos = arrays[(int)Mesh.ArrayType.Vertex].AsVector3Array();
                    var idx = arrays[(int)Mesh.ArrayType.Index].AsInt32Array();
                    int base0 = v.Count;
                    var shapes = m.SurfaceGetBlendShapeArrays(s);
                    for (int b = 0; b < shapes.Count; b++)
                    {
                        var name = m.GetBlendShapeName(b).ToString();
                        var moved = shapes[b][(int)Mesh.ArrayType.Vertex].AsVector3Array();
                        // whole positions or changes: changes are millimetres, positions about a metre
                        bool whole = moved.Length > 0 && moved.Average(p => p.Length()) > 0.1f;
                        if (!keys.TryGetValue(name, out var list))
                            keys[name] = list = Enumerable.Repeat(Vector3.Zero, base0).ToList();
                        while (list.Count < base0) list.Add(Vector3.Zero);
                        for (int i = 0; i < pos.Length; i++)
                            list.Add(i < moved.Length ? (whole ? moved[i] - pos[i] : moved[i]) : Vector3.Zero);
                    }
                    v.AddRange(pos);
                    for (int t = 0; t + 2 < idx.Length; t += 3)          // Godot turns glTF's winding round: turn it back
                        f.AddRange([idx[t] + base0, idx[t + 2] + base0, idx[t + 1] + base0]);
                }
            }
            foreach (var list in keys.Values)
                while (list.Count < v.Count) list.Add(Vector3.Zero);
            return new Shape { V = v.ToArray(), F = f.ToArray(), Keys = keys.ToDictionary(k => k.Key, k => k.Value.ToArray()) };
        }

        public Vector3[] With(IEnumerable<string> on)
        {
            var p = (Vector3[])V.Clone();
            foreach (var name in on)
                if (Keys.TryGetValue(name, out var d))
                    for (int i = 0; i < p.Length; i++)
                        p[i] += d[i];
            return p;
        }
    }

    /// <summary>Points in a uniform grid of cubes, for finding near ones.</summary>
    private sealed class Grid
    {
        private readonly float _cell;
        private readonly Dictionary<(int, int, int), List<int>> _cells = new();

        public Grid(float cell) => _cell = cell;

        public (int, int, int) Key(Vector3 p) =>
            ((int)MathF.Floor(p.X / _cell), (int)MathF.Floor(p.Y / _cell), (int)MathF.Floor(p.Z / _cell));

        public void Add(int item, Vector3 lo, Vector3 hi)
        {
            var (a, b, c) = Key(lo);
            var (x, y, z) = Key(hi);
            for (int i = a; i <= x; i++)
                for (int j = b; j <= y; j++)
                    for (int k = c; k <= z; k++)
                    {
                        if (!_cells.TryGetValue((i, j, k), out var list))
                            _cells[(i, j, k)] = list = new List<int>();
                        list.Add(item);
                    }
        }

        public IEnumerable<int> Near(Vector3 p, float radius)
        {
            var (a, b, c) = Key(p - Vector3.One * radius);
            var (x, y, z) = Key(p + Vector3.One * radius);
            for (int i = a; i <= x; i++)
                for (int j = b; j <= y; j++)
                    for (int k = c; k <= z; k++)
                        if (_cells.TryGetValue((i, j, k), out var list))
                            foreach (var item in list)
                                yield return item;
        }
    }

    /// <summary>A garment's triangles at one slider setting, for casting rays at.</summary>
    private sealed class Cloth
    {
        private const float Cell = 0.02f;
        private readonly Vector3[] _a, _b, _c, _n;
        private readonly Grid _grid = new(Cell);
        private readonly int[] _stamp;
        private int _ray;

        public Cloth(Vector3[] v, int[] f)
        {
            int n = f.Length / 3;
            _a = new Vector3[n]; _b = new Vector3[n]; _c = new Vector3[n]; _n = new Vector3[n];
            _stamp = new int[n];
            for (int t = 0; t < n; t++)
            {
                _a[t] = v[f[3 * t]]; _b[t] = v[f[3 * t + 1]]; _c[t] = v[f[3 * t + 2]];
                _n[t] = (_b[t] - _a[t]).Cross(_c[t] - _a[t]).Normalized();
                var lo = _a[t].Min(_b[t]).Min(_c[t]);
                var hi = _a[t].Max(_b[t]).Max(_c[t]);
                _grid.Add(t, lo, hi);
            }
        }

        /// <summary>The distance along DIR from FROM to the nearest cloth on the segment [FROM - back,
        /// FROM + ahead], negative behind; only cloth facing the way DIR does when facing is set.
        /// NaN if none.</summary>
        public float Along(Vector3 from, Vector3 dir, float back, float ahead, bool facing)
        {
            _ray++;
            float best = float.NaN;
            float length = back + ahead;
            var start = from - dir * back;
            for (float s = 0; s <= length + Cell; s += Cell)
            {
                var at = start + dir * Mathf.Min(s, length);
                foreach (var t in _grid.Near(at, Cell * 0.5f))
                {
                    if (_stamp[t] == _ray)
                        continue;
                    _stamp[t] = _ray;
                    if (facing && _n[t].Dot(dir) <= Facing)
                        continue;
                    if (Hit(start, dir, t) is { } d && d <= length)
                    {
                        float along = d - back;
                        if (float.IsNaN(best) || MathF.Abs(along) < MathF.Abs(best))
                            best = along;
                    }
                }
            }
            return best;
        }

        private float? Hit(Vector3 o, Vector3 d, int t)          // Moller-Trumbore, both sides
        {
            var e1 = _b[t] - _a[t];
            var e2 = _c[t] - _a[t];
            var p = d.Cross(e2);
            float det = e1.Dot(p);
            if (MathF.Abs(det) < 1e-12f)
                return null;
            float inv = 1f / det;
            var s = o - _a[t];
            float u = s.Dot(p) * inv;
            if (u < 0 || u > 1)
                return null;
            var q = s.Cross(e1);
            float w = d.Dot(q) * inv;
            if (w < 0 || u + w > 1)
                return null;
            float dist = e2.Dot(q) * inv;
            return dist >= 0 ? dist : null;
        }
    }

    /// <summary>The skin GARMENT covers on BODY (its mesh, from the file BODYFILE): hidden per
    /// triangle and metres to tuck per vertex.</summary>
    public static (bool[] Hidden, float[] Tuck) For(AssetLoader loader, string bodyFile, MeshInstance3D body, Node garment, string garmentFolder)
    {
        var key = (bodyFile, garmentFolder);
        if (Done.TryGetValue(key, out var known))
            return known;
        var clock = Stopwatch.StartNew();
        var skin = Shape.Of([body]);
        var cloth = Shape.Of(AssetLoader.Walk(garment).OfType<MeshInstance3D>());
        var result = Work(skin, cloth, Given(loader, skin, garment, garmentFolder));
        // cloth that hangs on chains moves away from the legs: the skin below where it hangs stays whole
        if (AssetLoader.Walk(garment).OfType<MeshInstance3D>().Where(m => m.HasMeta("extras"))
                .Select(m => m.GetMeta("extras").AsGodotDictionary()).FirstOrDefault(x => x.ContainsKey("hangs_below")) is { } hangs)
        {
            var top = hangs["hangs_below"].AsSingle();
            for (int t = 0; t < result.Hidden.Length; t++)
                if (skin.V[skin.F[3 * t]].Y < top || skin.V[skin.F[3 * t + 1]].Y < top || skin.V[skin.F[3 * t + 2]].Y < top)
                    result.Hidden[t] = false;
            for (int v = 0; v < result.Tuck.Length; v++)
                if (skin.V[v].Y < top)
                    result.Tuck[v] = 0;
        }
        Done[key] = result;
        GD.Print($"  covered skin of {Path.GetFileName(garmentFolder)} on {Path.GetFileName(Path.GetDirectoryName(bodyFile))}, " +
                 $"worked out: {result.Hidden.Count(h => h)} of {result.Hidden.Length} triangles hidden, " +
                 $"{result.Tuck.Count(t => t > 0)} vertices tucked, {clock.ElapsedMilliseconds} ms");
        return result;
    }

    /// <summary>The skin the garment's author hid on the body it was fitted to, carried over to this one.</summary>
    private static bool[]? Given(AssetLoader loader, Shape skin, Node garment, string garmentFolder)
    {
        var extras = AssetLoader.Walk(garment).OfType<MeshInstance3D>().Where(m => m.HasMeta("extras"))
            .Select(m => m.GetMeta("extras").AsGodotDictionary()).FirstOrDefault(x => x.ContainsKey("given"));
        if (extras is null)
            return null;
        var file = Path.Combine(garmentFolder, "..", "..", "bodies", extras["body"].AsString(), "mesh.glb");
        if (!File.Exists(file))
            return null;
        var fitted = loader.LoadGlb(file);
        var them = Shape.Of(AssetLoader.Walk(fitted).OfType<MeshInstance3D>().Take(1));
        fitted.Free();
        if (them.V.Length != extras["body_vertices"].AsInt32())
            return null;
        var bits = Convert.FromBase64String(extras["given"].AsString());
        var grid = new Grid(Carried);
        for (int i = 0; i < them.V.Length; i++)
            grid.Add(i, them.V[i], them.V[i]);
        var given = new bool[skin.V.Length];
        for (int i = 0; i < skin.V.Length; i++)
        {
            int best = -1;
            float bestD = Carried;
            foreach (var j in grid.Near(skin.V[i], Carried))
            {
                float d = skin.V[i].DistanceTo(them.V[j]);
                if (d < bestD) { bestD = d; best = j; }
            }
            given[i] = best >= 0 && (bits[best / 8] >> (best % 8) & 1) != 0;
        }
        return given;
    }

    private static (bool[] Hidden, float[] Tuck) Work(Shape skin, Shape cloth, bool[]? given)
    {
        int n = skin.V.Length, tris = skin.F.Length / 3;
        // vertices in one place are one (the skin is split along its UV seams)
        var place = new int[n];
        var first = new Dictionary<(long, long, long), int>();
        var places = new List<int>();
        for (int i = 0; i < n; i++)
        {
            var p = skin.V[i];
            var k = ((long)MathF.Round(p.X * 1e6f), (long)MathF.Round(p.Y * 1e6f), (long)MathF.Round(p.Z * 1e6f));
            if (!first.TryGetValue(k, out var w))
            {
                first[k] = w = places.Count;
                places.Add(i);
            }
            place[i] = w;
        }
        int m = places.Count;

        // the slider settings: rest, each key alone, then all at 1 and all at -1
        var keys = skin.Keys.Keys.ToList();
        var states = new List<string[]> { Array.Empty<string>() };
        states.AddRange(keys.Select(k => new[] { k }));
        foreach (bool less in new[] { false, true })
        {
            var all = keys.Where(k => k.EndsWith(Less) == less).ToArray();
            if (all.Length > 1)
                states.Add(all);
        }

        var off = new float[states.Count][];
        Vector3[] restNormals = [];
        for (int s = 0; s < states.Count; s++)
        {
            var bv = skin.With(states[s]);
            var normals = Normals(bv, skin.F, place, m);
            if (s == 0) restNormals = normals;
            var c = new Cloth(cloth.With(states[s].Where(cloth.Keys.ContainsKey)), cloth.F);
            off[s] = new float[n];
            for (int i = 0; i < n; i++)
                off[s][i] = c.Along(bv[i], normals[i], Under, Over, facing: true);
        }

        var whole = new bool[m];
        Array.Fill(whole, true);
        for (int i = 0; i < n; i++)
        {
            bool covered = states.Count > 0 && Enumerable.Range(0, states.Count).All(s => !float.IsNaN(off[s][i]));
            if (given is not null && given[i]) covered = true;
            whole[place[i]] &= covered;
        }
        Folds(skin, place, m, places, whole, restNormals, new Cloth(cloth.V, cloth.F));

        // deep: covered, and far enough from bare skin that no gap shows (more where the cloth is loose)
        var bare = new Grid(0.02f);
        bool anyBare = false;
        for (int w = 0; w < m; w++)
            if (!whole[w]) { bare.Add(w, skin.V[places[w]], skin.V[places[w]]); anyBare = true; }
        var deep = new bool[m];
        for (int w = 0; w < m; w++)
        {
            if (!whole[w]) continue;
            if (!anyBare) { deep[w] = true; continue; }
            int i = places[w];
            float gap = 0;
            for (int s = 0; s < states.Count; s++)
                if (!float.IsNaN(off[s][i])) gap = MathF.Max(gap, off[s][i]);
            float need = Margin + LookIn * gap;
            deep[w] = !bare.Near(skin.V[i], need).Any(b => skin.V[places[b]].DistanceTo(skin.V[i]) <= need);
        }
        var hidden = new bool[tris];
        var shown = new bool[n];
        for (int t = 0; t < tris; t++)
        {
            hidden[t] = deep[place[skin.F[3 * t]]] && deep[place[skin.F[3 * t + 1]]] && deep[place[skin.F[3 * t + 2]]];
            if (!hidden[t])
                for (int c = 0; c < 3; c++) shown[skin.F[3 * t + c]] = true;
        }
        // the covered skin left under the garment's edges goes in, under the cloth at every setting
        var deepest = new float[m];
        for (int i = 0; i < n; i++)
        {
            if (!whole[place[i]] || !shown[i]) continue;
            float least = Over;
            for (int s = 0; s < states.Count; s++)
                least = MathF.Min(least, float.IsNaN(off[s][i]) ? Over : off[s][i]);
            deepest[place[i]] = MathF.Max(deepest[place[i]], Mathf.Clamp(Below - least, Tuck, TuckMax));
        }
        var tuck = new float[n];
        for (int i = 0; i < n; i++)
            tuck[i] = deepest[place[i]];
        return (hidden, tuck);
    }

    /// <summary>Smooth normals over the welded mesh, by area.</summary>
    private static Vector3[] Normals(Vector3[] v, int[] f, int[] place, int m)
    {
        var sum = new Vector3[m];
        for (int t = 0; t < f.Length / 3; t++)
        {
            var a = v[f[3 * t]];
            var fn = (v[f[3 * t + 1]] - a).Cross(v[f[3 * t + 2]] - a);
            for (int c = 0; c < 3; c++) sum[place[f[3 * t + c]]] += fn;
        }
        var n = new Vector3[v.Length];
        for (int i = 0; i < v.Length; i++)
            n[i] = sum[place[i]].Normalized();
        return n;
    }

    /// <summary>Bare patches that are really under the garment: a fold of the body with covered skin
    /// all round it, and cloth over it in the way that skin faces. A hole cut in the garment has no
    /// cloth there, and stays bare.</summary>
    private static void Folds(Shape skin, int[] place, int m, List<int> places, bool[] whole, Vector3[] normals, Cloth cloth)
    {
        if (!whole.Any(w => w)) return;
        var next = new List<int>[m];
        for (int w = 0; w < m; w++) next[w] = new List<int>();
        for (int t = 0; t < skin.F.Length / 3; t++)
            for (int c = 0; c < 3; c++)
            {
                int a = place[skin.F[3 * t + c]], b = place[skin.F[3 * t + (c + 1) % 3]];
                if (!whole[a] && !whole[b]) { next[a].Add(b); next[b].Add(a); }
            }
        var covered = new Grid(Fold);
        for (int w = 0; w < m; w++)
            if (whole[w]) covered.Add(w, skin.V[places[w]], skin.V[places[w]]);
        var seen = new bool[m];
        var add = new List<int>();
        for (int start = 0; start < m; start++)
        {
            if (whole[start] || seen[start]) continue;
            var patch = new List<int> { start };
            seen[start] = true;
            for (int q = 0; q < patch.Count && patch.Count < FoldVerts; q++)
                foreach (var b in next[patch[q]])
                    if (!seen[b]) { seen[b] = true; patch.Add(b); }
            if (patch.Count >= FoldVerts)
            {
                // the rest of this large patch is marked seen as it is reached; it is no fold
                for (int q = 0; q < patch.Count; q++)
                    foreach (var b in next[patch[q]])
                        if (!seen[b]) { seen[b] = true; patch.Add(b); }
                continue;
            }
            int under = 0;
            foreach (var w in patch)
            {
                var p = skin.V[places[w]];
                var around = Vector3.Zero;
                foreach (var c in covered.Near(p, Fold))
                    if (skin.V[places[c]].DistanceTo(p) <= Fold)
                        around += normals[places[c]];
                if (around.LengthSquared() > 0 && !float.IsNaN(cloth.Along(p, around.Normalized(), 0, FoldOver, facing: false)))
                    under++;
            }
            if (under > 0.9f * patch.Count)
                add.AddRange(patch);
        }
        foreach (var w in add) whole[w] = true;
    }
}
