using System;
using System.Collections.Generic;
using System.Linq;
using System.Runtime.InteropServices;
using Godot;

namespace NpcWorld.Adapter;

/// <summary>
/// An NPC's collision shapes and masses, which follow its sliders (docs/formats/sliders.md, Physics).
///
/// Every head and body brings, in its mesh's extras, one convex shape per bone that carries skin,
/// with the bone's volume and density, and for each slider key how the shape's points move and how
/// much volume it adds. Each bone gets an AnimatableBody3D on a BoneAttachment3D, so the shapes move
/// with the animation and push what they touch; its mass is in the body's "mass" metadata, ready for
/// a ragdoll. <see cref="SetSlider"/> moves the shapes' points and changes the masses at once.
/// </summary>
public partial class NpcPhysics : Node3D
{
    private sealed class KeyEffect
    {
        public float Density;
        public float Volume;
        public Vector3[] Moves = [];
    }

    private sealed class Piece
    {
        public string Bone = "";
        public float Volume, Density;
        public Vector3[] Points = [];
        public readonly Dictionary<string, KeyEffect> Keys = new();
        public readonly ConvexPolygonShape3D Shape = new();
    }

    private const float Unit = 0.0001f;                       // metres: the unit points are stored in
    private readonly List<Piece> _pieces = [];
    private readonly Dictionary<string, float> _keys = new();  // shape key -> 0..1
    private readonly Dictionary<string, AnimatableBody3D> _bodies = new();
    private readonly Dictionary<string, (Vector3 Offset, Vector3 Scale)> _bone = new();

    /// <summary>How <see cref="NpcBones"/> changed a bone, in the bone's frame: its shapes, which a
    /// slider's key has moved already, move back by the offset, so they stay on the skin, and scale
    /// with it, and so does the mass. Call <see cref="Update"/> after the last bone.</summary>
    public void SetBone(string bone, Vector3 offset, Vector3 scale) => _bone[bone] = (offset, scale);

    /// <summary>The NPC's mass in kilograms, at its current slider values.</summary>
    public float Mass { get; private set; }

    /// <summary>Each bone's mass in kilograms, at the current slider values.</summary>
    public Dictionary<string, float> BoneMass { get; } = new();

    /// <summary>Takes the shapes of one head or body: every mesh under <paramref name="piece"/>
    /// with physics in its extras. Call it before the piece's meshes move to another skeleton:
    /// points are put in their bone's frame by the mesh's own bind poses.</summary>
    public int Collect(Node piece)
    {
        int found = 0;
        foreach (var mesh in AssetLoader.Walk(piece).OfType<MeshInstance3D>())
        {
            if (!mesh.HasMeta("extras") || mesh.Skin is null)
                continue;
            var extras = mesh.GetMeta("extras").AsGodotDictionary();
            if (!extras.ContainsKey("physics"))
                continue;
            var data = extras["physics"].AsGodotDictionary();
            var skeleton = mesh.GetNodeOrNull<Skeleton3D>(mesh.Skeleton);
            var binds = new Dictionary<string, Transform3D>();
            for (int k = 0; k < mesh.Skin.GetBindCount(); k++)
            {
                var name = mesh.Skin.GetBindName(k);          // the importer binds by bone index
                if (string.IsNullOrEmpty(name) && skeleton is not null)
                    name = skeleton.GetBoneName(mesh.Skin.GetBindBone(k));
                binds[name] = mesh.Skin.GetBindPose(k);
            }
            var bones = data["bones"].AsGodotArray();
            var mine = new List<Piece>();
            foreach (var b in bones.Select(x => x.AsGodotDictionary()))
            {
                var name = b["bone"].AsString();
                if (!binds.TryGetValue(name, out var bind))
                    continue;
                var shape = new Piece
                {
                    Bone = name, Volume = (float)b["volume"].AsDouble(), Density = (float)b["density"].AsDouble(),
                    Points = Decode(b["points"].AsString()).Select(p => bind * p).ToArray(),
                };
                mine.Add(shape);
            }
            var keys = data["keys"].AsGodotDictionary();
            foreach (var (key, value) in keys)
            {
                var k = value.AsGodotDictionary();
                var moves = Decode(k["points"].AsString());
                var volume = k["volume"].AsGodotArray();
                int at = 0;
                for (int i = 0; i < mine.Count; i++)
                {
                    var basis = binds[mine[i].Bone].Basis;
                    mine[i].Keys[key.AsString()] = new KeyEffect
                    {
                        Density = (float)k["density"].AsDouble(), Volume = (float)volume[i].AsDouble(),
                        Moves = moves.Skip(at).Take(mine[i].Points.Length).Select(m => basis * m).ToArray(),
                    };
                    at += mine[i].Points.Length;
                }
            }
            _pieces.AddRange(mine);
            found += mine.Count;
        }
        return found;
    }

    /// <summary>Hangs the shapes on the skeleton's bones. Call once, after Collect.</summary>
    public void Build(Skeleton3D skeleton)
    {
        foreach (var group in _pieces.GroupBy(p => p.Bone))
        {
            if (skeleton.FindBone(group.Key) < 0)
                continue;
            var attach = new BoneAttachment3D { Name = group.Key + "_physics", BoneName = group.Key };
            skeleton.AddChild(attach);
            // with SyncToPhysics, its default, a body ignores the movement of the bone it hangs on
            var body = new AnimatableBody3D { Name = "Body", SyncToPhysics = false };
            attach.AddChild(body);
            int n = 0;
            foreach (var p in group)
                body.AddChild(new CollisionShape3D { Name = $"Shape{n++}", Shape = p.Shape });
            _bodies[group.Key] = body;
        }
        Update();
    }

    /// <summary>Sets a slider, -1 to 1: its key takes the positive part, its _minus key the
    /// negative. Returns whether any shape has the slider.</summary>
    public bool SetSlider(string name, float value)
    {
        _keys[name] = Mathf.Max(value, 0f);
        _keys[name + "_minus"] = Mathf.Max(-value, 0f);
        Update();
        return _pieces.Any(p => p.Keys.ContainsKey(name) || p.Keys.ContainsKey(name + "_minus"));
    }

    /// <summary>Puts the shapes and masses at the current sliders and bones.</summary>
    public void Update()
    {
        BoneMass.Clear();
        foreach (var p in _pieces)
        {
            var points = (Vector3[])p.Points.Clone();
            float mass = p.Volume * p.Density;
            foreach (var (key, effect) in p.Keys)
            {
                if (!_keys.TryGetValue(key, out var w) || w == 0f)
                    continue;
                for (int i = 0; i < points.Length; i++)
                    points[i] += effect.Moves[i] * w;
                mass += effect.Volume * effect.Density * w;
            }
            if (_bone.TryGetValue(p.Bone, out var b))
            {
                for (int i = 0; i < points.Length; i++)
                    points[i] = (points[i] - b.Offset) * b.Scale;
                mass *= b.Scale.X * b.Scale.Y * b.Scale.Z;
            }
            p.Shape.Points = points;
            BoneMass[p.Bone] = BoneMass.GetValueOrDefault(p.Bone) + mass;
        }
        Mass = BoneMass.Values.Sum();
        foreach (var (bone, body) in _bodies)
            body.SetMeta("mass", BoneMass.GetValueOrDefault(bone));
    }

    private static Vector3[] Decode(string text)
    {
        var raw = MemoryMarshal.Cast<byte, short>(Convert.FromBase64String(text));
        var out_ = new Vector3[raw.Length / 3];
        for (int i = 0; i < out_.Length; i++)
            out_[i] = new Vector3(raw[3 * i], raw[3 * i + 1], raw[3 * i + 2]) * Unit;
        return out_;
    }
}
