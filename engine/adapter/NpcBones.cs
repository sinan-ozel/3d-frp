using System.Collections.Generic;
using System.Linq;
using Godot;

namespace NpcWorld.Adapter;

/// <summary>
/// The sliders that move bones (docs/formats/sliders.md, Bones).
///
/// `height` makes the whole body longer or shorter by s = 1 + height × <see cref="HeightRange"/>, and
/// broader by the square root of s, so its mass goes with the square of its height, as people's does.
/// Only the head keeps its size. Each bone scales the skin, garments and collision shapes on it, through
/// its bind poses: by s along the bone (its Y axis), by √s across. Its children's offsets scale the
/// same way, and the Hips' movement in the clips by s (Skeleton3D.MotionScale). Nothing is fitted again.
///
/// The soft-tissue end bones (breasts, buttocks) follow the shape keys that move their skin: the
/// body's extras say how far each moves per key (`bone_moves`). The bone and its bind poses move
/// together, so the skin stays where the shape key put it and only the pivot follows. The upper
/// arms move the same way when a key broadens the shoulders, and everything below them goes along.
/// The eye bones follow the head's keys that move the eyes (eye_distance), and the eyeballs on them go
/// along: no shape key moves an eyeball, so its skin is carried (<see cref="Carried"/>), not kept.
/// </summary>
public partial class NpcBones : Node
{
    /// <summary>The share of their length that `height` at 1 adds to the bones, and at -1 takes away.
    /// With the head's size unchanged, 10.35% of the body's height: a man of 173 cm goes from 155 to
    /// 191 cm, a woman of 159 from 143 to 176.</summary>
    public const float HeightRange = 0.1158f;

    /// <summary>Bones whose skin goes with them when a slider moves them: the eyeballs, which no shape key
    /// moves (eye_distance moves the lids round them, and the eye bones by as much).</summary>
    private static readonly HashSet<string> Carried = ["LeftEye", "RightEye"];

    private Skeleton3D _skeleton = null!;
    private NpcPhysics? _physics;
    private Transform3D[] _rest = [];
    private Transform3D[] _globalRest = [];
    private bool[] _stretch = [];
    private float _motionScale = 1f;
    private readonly Dictionary<string, Dictionary<string, Vector3>> _moves = new();   // key -> bone -> metres
    private readonly Dictionary<string, float> _keys = new();
    private float _height;
    private Vector3 _position;                                 // of the skeleton: up by the soles of the shoes
    private bool[] _soft = [];
    private readonly List<(Skin Skin, int Bind, string Bone, Transform3D Pose)> _binds = [];

    /// <summary>Takes the `bone_moves` of every mesh under <paramref name="piece"/>.</summary>
    public void Collect(Node piece)
    {
        foreach (var mesh in AssetLoader.Walk(piece).OfType<MeshInstance3D>())
        {
            if (!mesh.HasMeta("extras") || mesh.GetMeta("extras").AsGodotDictionary() is not { } x || !x.ContainsKey("bone_moves"))
                continue;
            foreach (var (key, bones) in x["bone_moves"].AsGodotDictionary())
                foreach (var (bone, move) in bones.AsGodotDictionary())
                {
                    var v = move.AsGodotArray();
                    var to = _moves.TryGetValue(key.AsString(), out var m) ? m : _moves[key.AsString()] = new();
                    to[bone.AsString()] = new Vector3((float)v[0].AsDouble(), (float)v[1].AsDouble(), (float)v[2].AsDouble());
                }
        }
    }

    /// <summary>Remembers the skeleton's rests and every bind pose of the bones that change. Call once,
    /// when every mesh is on the skeleton.</summary>
    public void Build(Skeleton3D skeleton, NpcPhysics? physics)
    {
        _skeleton = skeleton;
        _physics = physics;
        int n = skeleton.GetBoneCount();
        _rest = Enumerable.Range(0, n).Select(skeleton.GetBoneRest).ToArray();
        _globalRest = Enumerable.Range(0, n).Select(skeleton.GetBoneGlobalRest).ToArray();
        int head = skeleton.FindBone("Head");
        _stretch = Enumerable.Range(0, n).Select(b => !Below(skeleton, b, head)).ToArray();
        _motionScale = skeleton.MotionScale;
        _position = skeleton.Position;
        var soft = _moves.Values.SelectMany(m => m.Keys).ToHashSet();
        _soft = Enumerable.Range(0, n).Select(b => soft.Contains(skeleton.GetBoneName(b)) && skeleton.GetBoneChildren(b).Length == 0).ToArray();
        foreach (var mesh in AssetLoader.Walk(skeleton).OfType<MeshInstance3D>())
            for (int k = 0; mesh.Skin is not null && k < mesh.Skin.GetBindCount(); k++)
            {
                var name = mesh.Skin.GetBindName(k);          // the importer binds by bone index
                if (string.IsNullOrEmpty(name) && mesh.GetNodeOrNull<Skeleton3D>(mesh.Skeleton) is { } own)
                    name = own.GetBoneName(mesh.Skin.GetBindBone(k));
                if (skeleton.FindBone(name) is var b && b >= 0 && (_stretch[b] || _soft[b]))
                    _binds.Add((mesh.Skin, k, name, mesh.Skin.GetBindPose(k)));
            }
    }

    /// <summary>How many bind poses follow the soft bones, and on how many meshes.</summary>
    public string Summary => $"{_binds.Count} bind poses on {_binds.Select(x => x.Skin).Distinct().Count()} meshes, {_moves.Values.SelectMany(m => m.Keys).Distinct().Count()} soft bones";

    private static bool Below(Skeleton3D s, int bone, int ancestor)
    {
        for (int b = s.GetBoneParent(bone); b >= 0 && ancestor >= 0; b = s.GetBoneParent(b))
            if (b == ancestor)
                return true;
        return false;
    }

    /// <summary>Sets a slider, -1 to 1. Returns whether it moves any bone.</summary>
    public bool SetSlider(string name, float value)
    {
        bool found;
        if (name == "height")
        {
            _height = value;
            found = true;
        }
        else
        {
            _keys[name] = Mathf.Max(value, 0f);
            _keys[name + "_minus"] = Mathf.Max(-value, 0f);
            found = _moves.ContainsKey(name) || _moves.ContainsKey(name + "_minus");
        }
        if (found)
            Update();
        return found;
    }

    private void Update()
    {
        if (_rest.Length == 0)
            return;
        float s = 1f + _height * HeightRange, across = Mathf.Sqrt(s);
        Vector3 ScaleOf(int b) => b < 0 || !_stretch[b] ? Vector3.One
            : _soft[b] ? Vector3.One * across : new Vector3(across, s, across);
        var offset = new Dictionary<int, Vector3>();               // soft bone -> metres, in the model's rest frame
        foreach (var (key, bones) in _moves)
            if (_keys.TryGetValue(key, out var w) && w != 0f)
                foreach (var (bone, move) in bones)
                    if (_skeleton.FindBone(bone) is var b && b >= 0)
                        offset[b] = offset.GetValueOrDefault(b) + move * w;
        for (int b = 0; b < _rest.Length; b++)
        {
            var rest = _rest[b];
            int parent = _skeleton.GetBoneParent(b);
            if (offset.TryGetValue(b, out var d))
            {
                var parentBasis = parent >= 0 ? _globalRest[parent].Basis : Basis.Identity;
                rest.Origin += parentBasis.Inverse() * d;
            }
            rest.Origin *= ScaleOf(parent);
            _skeleton.SetBoneRest(b, rest);
            _skeleton.SetBonePosePosition(b, rest.Origin);
        }
        // how far each bone has moved in all, with the bones above it
        Vector3 Moved(int b) => b < 0 ? Vector3.Zero : offset.GetValueOrDefault(b) + Moved(_skeleton.GetBoneParent(b));
        foreach (var (skin, k, bone, pose) in _binds)
        {
            int b = _skeleton.FindBone(bone);
            var local = Carried.Contains(bone) ? Vector3.Zero : _globalRest[b].Basis.Inverse() * Moved(b);
            skin.SetBindPose(k, new Transform3D(Basis.FromScale(ScaleOf(b)), Vector3.Zero) * new Transform3D(Basis.Identity, -local) * pose);
        }
        // the legs lift the feet by s, but the feet, and the soles under them, grow by √s
        int foot = _skeleton.FindBone("LeftFoot");
        float ankle = foot >= 0 ? _globalRest[foot].Origin.Y : 0f;
        _skeleton.Position = _position with { Y = _position.Y * across + ankle * (across - s) };
        _skeleton.MotionScale = _motionScale * s;
        if (_physics is not null)
        {
            for (int b = 0; b < _rest.Length; b++)
                if (_stretch[b] || _soft[b])
                    _physics.SetBone(_skeleton.GetBoneName(b), _globalRest[b].Basis.Inverse() * Moved(b), ScaleOf(b));
            _physics.Update();
        }
    }
}
