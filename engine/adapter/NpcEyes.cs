using System.Linq;
using Godot;

namespace NpcWorld.Adapter;

/// <summary>
/// Turns the eyeballs where the face looks (docs/formats/face_clips.md, Eyes).
///
/// The ARKit gaze shapes (eyeLookOutLeft, eyeLookUpRight, ...) move only the skin round the eyes;
/// the eyeballs are not in them. This reads their weights from the head, as a facial clip sets them,
/// and turns the LeftEye and RightEye bones to match: a weight of 1 is the furthest an eye turns.
/// It runs after the animation, so the eyes turn with the head as well.
/// </summary>
public partial class NpcEyes : SkeletonModifier3D
{
    private const float Side = 30f, Up = 20f, Down = 25f;     // degrees at a gaze weight of 1

    private sealed class Eye
    {
        public int Bone;
        public Quaternion Rest;
        public Basis Parent;                                    // the parent's rest, in the skeleton
        public int In, Out, LookUp, LookDown;                   // blend shape indices on the head
        public float Toward;                                    // +1 when looking "out" is to the subject's left
    }

    private MeshInstance3D _head = null!;
    private Eye[] _eyes = [];

    /// <summary>Hangs the eye turner on the skeleton, if it has eye bones and a part of the NPC has the
    /// gaze shapes. Null otherwise.</summary>
    public static NpcEyes? Attach(Skeleton3D skeleton, Node3D root)
    {
        var head = AssetLoader.Walk(root).OfType<MeshInstance3D>().FirstOrDefault(m => m.FindBlendShapeByName("eyeLookOutLeft") >= 0);
        if (head is null)
            return null;
        var eyes = new[] { ("Left", 1f), ("Right", -1f) }
            .Where(s => skeleton.FindBone(s.Item1 + "Eye") >= 0)
            .Select(s =>
            {
                int bone = skeleton.FindBone(s.Item1 + "Eye"), parent = skeleton.GetBoneParent(bone);
                return new Eye
                {
                    Bone = bone,
                    Rest = skeleton.GetBoneRest(bone).Basis.GetRotationQuaternion(),
                    Parent = parent < 0 ? Basis.Identity : skeleton.GetBoneGlobalRest(parent).Basis.Orthonormalized(),
                    In = head.FindBlendShapeByName("eyeLookIn" + s.Item1),
                    Out = head.FindBlendShapeByName("eyeLookOut" + s.Item1),
                    LookUp = head.FindBlendShapeByName("eyeLookUp" + s.Item1),
                    LookDown = head.FindBlendShapeByName("eyeLookDown" + s.Item1),
                    Toward = s.Item2,
                };
            }).ToArray();
        if (eyes.Length == 0)
            return null;
        var node = new NpcEyes { Name = "Eyes", _head = head, _eyes = eyes };
        skeleton.AddChild(node);
        return node;
    }

    private float Weight(int shape) => shape < 0 ? 0f : _head.GetBlendShapeValue(shape);

    public override void _ProcessModificationWithDelta(double delta)
    {
        if (GetSkeleton() is not { } skeleton)
            return;
        foreach (var e in _eyes)
        {
            // to the subject's left (+X, as it faces +Z), and up
            float left = e.Toward * (Weight(e.Out) - Weight(e.In)) * Side;
            float up = Weight(e.LookUp) * Up - Weight(e.LookDown) * Down;
            var turn = new Basis(Vector3.Up, Mathf.DegToRad(left)) * new Basis(Vector3.Right, -Mathf.DegToRad(up));
            var local = (e.Parent.Inverse() * turn * e.Parent).GetRotationQuaternion();
            skeleton.SetBonePoseRotation(e.Bone, (local * e.Rest).Normalized());
        }
    }
}
