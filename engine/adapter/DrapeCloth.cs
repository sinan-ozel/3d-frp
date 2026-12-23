using System.Collections.Generic;
using System.Linq;
using Godot;

namespace NpcWorld.Adapter;

/// <summary>
/// Moves the cloth of a garment that hangs free below the hips, such as a long skirt, as one piece of
/// cloth (docs/formats/garments.md, Hanging cloth).
///
/// The garment hangs on chains of bones named Drape_&lt;n&gt;_a, _b, ... from the hips down, n going round
/// the body. Their joints are the points of a grid: rows down a chain, columns round the body. The top
/// row stays where the hips put it; the rest fall, swing and are pulled back towards where the cloth hangs
/// at rest, turned as the hips turn about the upright. Each frame is worked in steps of the same length,
/// at least one, while the hips move from where they were to where they are. Each point keeps its distance
/// to the one above, and does not get further than its rest distance from the ones beside it (cloth
/// stretches little, but folds), so a leg that pushes one chain pulls its neighbours along. Capsules on the
/// thighs and shins push out the points, the edges between them and the middles of the grid's cells,
/// straight out from the hips, to no nearer than they are at rest: a knee carries the cloth forward instead
/// of coming through between two chains. Then each bone is turned to point at the next joint.
///
/// The cloth is heavier near the hips than at the hem: a point's mass goes from <see cref="Heavy"/> times
/// the hem's, on the row below the hips, down to the hem's. When two points are pulled together or pushed
/// off a leg, the lighter moves more. The points are also pulled back to where the clip puts them harder
/// near the hips (<see cref="PullTop"/>) than at the hem (<see cref="PullHem"/>), so the cloth swings
/// most at the hem. The cloth also resists bending along each chain (<see cref="BendThigh"/>): not at the hips,
/// where it hangs from, but strongly down the thighs, and less and less from the knees to the hem. So the
/// part over the thighs swings out from the hips as one panel when a knee pushes it, and the cloth near the
/// top of the thigh goes with it, instead of the knee folding the cloth and the thigh coming through above.
/// A garment's <c>flare</c> (metres, in garment.yaml) stands the cloth off the hips: the
/// rest shape is widened that much, straight out from the hips, from the second row down, and the rows
/// below hang that much further out too.
/// </summary>
public partial class DrapeCloth : SkeletonModifier3D
{
    public const string Prefix = "Drape_";
    private const double Step = 1.0 / 120.0;   // seconds: the same cloth at any frame rate
    private const int Passes = 4;              // of the distances and collisions, each step
    private const float Gravity = 3.0f;        // metres a second squared: the rest shape already hangs, this
                                               // only keeps the swing down
    private const float Pull = 6.0f;           // per second: how fast a point goes back to where the clip puts it
    private const float PullTop = 2.0f, PullHem = 0.5f;   // times Pull, on the row below the hips and at the hem
    private const float Heavy = 6.0f;          // the mass of the row below the hips, in hem masses
    private const int FlareRows = 2;           // rows over which the flare grows to its full width
    private const float Drag = 3.0f;           // per second: how fast a swing dies
    private const float Stretch = 1.05f;       // the most a row stretches round the body, of its rest length
    private const float Radius = 0.02f;        // of the cloth, against the capsules
    private const float Thigh = 0.09f, Shin = 0.065f;
    private const float ThighFrom = 0.1f;      // of the way down the thigh where its capsule starts: above, it is in
                                               // the hips
    private const float BendThigh = 0.5f;          // of a bend taken out each pass, along the thighs; none at the hips,
                                               // and less from the knees to none at the hem: strong, not rigid
    private const int Around = 16;             // chains round the body, as tools/importers/drape.py makes them
    private const float Jump = 0.5f;           // metres in one frame: the NPC was put elsewhere, not moved

    /// <summary>A leg's capsule in the world: from A to B, of radius R.</summary>
    private readonly record struct Capsule(Vector3 A, Vector3 B, float R);

    /// <summary>One point of the grid: the head of a bone.</summary>
    private sealed class Point
    {
        public int Bone;
        public bool Top;
        public Vector3 Rest;                             // in the skeleton's rest pose, flared
        public float Light = 1f;                         // 1 / mass, in hem masses; 0 on the top row (held)
        public float PullRate = Pull;                    // per second
        public float Bend;                               // of a bend at this point taken out each pass
        public Vector3 Position, Previous, Target, Was;    // Was: the target the frame before
    }

    private readonly List<Point[]> _chains = [];           // round the body, each from the top down
    private readonly List<bool> _joined = [];              // per chain: whether the cloth goes on to the next one; not
                                                           // across a gap where a chain is missing (a coat open at the front)
    private readonly List<(int Bone, int Child, float Radius, bool Thigh)> _limbs = [];
    private readonly List<float[]> _clear = [];          // per leg capsule, per part of the cloth (Parts): its distance at rest
    private Vector3 _centre;                                // the hips, in the world, this frame
    private float _lastDt;                                  // of the last step: the speed in Position - Previous
    private bool _started;

    /// <summary>Hangs the chains among BONES on the skeleton. Null if there are none.</summary>
    public static DrapeCloth? Attach(Skeleton3D skeleton, IEnumerable<string> bones, string name, float flare = 0f, float hold = 1f)
    {
        var numbered = bones.Where(b => b.StartsWith(Prefix))
            .GroupBy(b => b[..b.LastIndexOf('_')])
            .Where(g => int.TryParse(g.Key[Prefix.Length..], out _))
            .OrderBy(g => int.Parse(g.Key[Prefix.Length..]))
            .Select(g => (N: int.Parse(g.Key[Prefix.Length..]),
                          Bones: g.OrderBy(b => b, System.StringComparer.Ordinal).Select(skeleton.FindBone).ToArray()))
            .Where(c => c.Bones.Length >= 2 && c.Bones.All(b => b >= 0))
            .ToList();
        var chains = numbered.Select(c => c.Bones).ToList();
        if (chains.Count == 0)
            return null;
        var cloth = new DrapeCloth { Name = name };
        int hips = skeleton.GetBoneParent(chains[0][0]);
        var centre = hips >= 0 ? skeleton.GetBoneGlobalRest(hips).Origin : Vector3.Zero;
        float knee = 0f, hem = float.MaxValue;
        foreach (var side in new[] { "LeftLowerLeg", "RightLowerLeg" })
            if (skeleton.FindBone(side) is int k and >= 0)
                knee += skeleton.GetBoneGlobalRest(k).Origin.Y / 2f;
        foreach (var c in chains)
            hem = Mathf.Min(hem, skeleton.GetBoneGlobalRest(c[^1]).Origin.Y);
        foreach (var c in chains)
        {
            var points = c.Select((b, r) =>
            {
                float f = c.Length > 2 ? (r - 1) / (float)(c.Length - 2) : 1f;     // 0 below the hips, 1 at the hem
                var rest = skeleton.GetBoneGlobalRest(b).Origin;
                var outward = new Vector3(rest.X - centre.X, 0f, rest.Z - centre.Z);
                if (outward.LengthSquared() > 1e-8f)
                    rest += outward.Normalized() * flare * Mathf.Min(1f, r / (float)FlareRows);
                return new Point
                {
                    Bone = b, Top = r == 0, Rest = rest,
                    Light = r == 0 ? 0f : 1f / Mathf.Lerp(Heavy, 1f, f),
                    PullRate = Pull * hold * Mathf.Lerp(PullTop, PullHem, f),
                    Bend = r == 0 || r == c.Length - 1 ? 0f
                        : BendThigh * Mathf.Clamp((rest.Y - hem) / Mathf.Max(knee - hem, 1e-3f), 0f, 1f),
                };
            }).ToArray();
            cloth._chains.Add(points);
        }
        // the chains are numbered round the body, 0 to Around - 1; a missing number is a gap in the cloth
        for (int i = 0; i < numbered.Count; i++)
            cloth._joined.Add((numbered[i].N + 1) % Around == numbered[(i + 1) % numbered.Count].N % Around);
        foreach (var side in new[] { "Left", "Right" })
        {
            cloth.Limb(skeleton, side + "UpperLeg", side + "LowerLeg", Thigh);
            cloth.Limb(skeleton, side + "LowerLeg", side + "Foot", Shin);
        }
        foreach (var l in cloth._limbs)
        {
            // how near the leg is to each part of the cloth at rest: it may come that near, not nearer
            Vector3 a = skeleton.GetBoneGlobalRest(l.Bone).Origin, b = skeleton.GetBoneGlobalRest(l.Child).Origin;
            if (l.Thigh)
                a = a.Lerp(b, ThighFrom);
            var clear = new List<float>();
            cloth.Parts((_, parts) =>
            {
                var middle = parts.Aggregate(Vector3.Zero, (m, q) => m + q.Rest) / parts.Length;
                clear.Add((middle - Closest(a, b, middle)).Length());
            });
            cloth._clear.Add(clear.ToArray());
        }
        skeleton.AddChild(cloth);
        return cloth;
    }

    private void Limb(Skeleton3D skeleton, string bone, string child, float radius)
    {
        int b = skeleton.FindBone(bone), c = skeleton.FindBone(child);
        if (b >= 0 && c >= 0)
            _limbs.Add((b, c, radius, radius == Thigh));
    }

    public override void _ProcessModificationWithDelta(double delta)
    {
        if (GetSkeleton() is not { } skeleton)
            return;
        var world = skeleton.GlobalTransform;
        bool jumped = false;
        int parent = skeleton.GetBoneParent(_chains[0][0].Bone);
        var hips = world * (parent >= 0 ? skeleton.GetBoneGlobalPose(parent) : Transform3D.Identity);
        _centre = hips.Origin;
        var turn = Upright(world.Basis * (parent >= 0 ? skeleton.GetBoneGlobalRest(parent).Basis : Basis.Identity), hips.Basis);
        foreach (var chain in _chains)
        {
            // where the clip puts the points: the top row on the hips; below, the cloth hangs as at rest,
            // turned only as the hips turn about the upright, so a tilted pelvis does not swing it out
            var top = (hips * skeleton.GetBoneRest(chain[0].Bone)).Origin;
            var from = chain[0].Rest;
            foreach (var p in chain)
            {
                var target = p.Top ? top : top + turn * (world.Basis * (p.Rest - from));
                jumped |= _started && target.DistanceTo(p.Target) > Jump;
                p.Was = p.Target;
                p.Target = target;
            }
        }
        if (!_started || jumped)
        {
            foreach (var p in _chains.SelectMany(c => c))
                (p.Position, p.Previous, p.Was) = (p.Target, p.Target, p.Target);
            _started = true;
            _lastDt = 0f;
        }
        else if (delta > 0)
        {
            var shapes = Shapes(skeleton, world);
            // the frame in steps of the same length, at least one: the cloth moves every frame the body does
            double time = Mathf.Min(delta, 0.1);
            int steps = Mathf.Max(1, (int)System.Math.Ceiling(time / Step - 1e-6));
            for (int i = 1; i <= steps; i++)
                Move((float)(time / steps), shapes, i / (float)steps);
        }
        Turn(skeleton, world);
    }

    /// <summary>How the hips have turned about the upright since the rest pose: REST and NOW are their
    /// turns in the world. Their lean, to the front and the sides, is left out.</summary>
    private static Quaternion Upright(Basis rest, Basis now)
    {
        var q = (now.Orthonormalized() * rest.Orthonormalized().Inverse()).GetRotationQuaternion();
        var twist = new Quaternion(0f, q.Y, 0f, q.W);
        return twist.LengthSquared() > 1e-9f ? twist.Normalized() : Quaternion.Identity;
    }

    /// <summary>The capsules, as segments in the world with their radius.</summary>
    private List<Capsule> Shapes(Skeleton3D skeleton, Transform3D world)
    {
        var shapes = new List<Capsule>();
        foreach (var l in _limbs)
        {
            Vector3 a = world * skeleton.GetBoneGlobalPose(l.Bone).Origin, b = world * skeleton.GetBoneGlobalPose(l.Child).Origin;
            if (l.Thigh)
                a = a.Lerp(b, ThighFrom);       // the top of the thigh is in the hips, where the cloth hangs from
            shapes.Add(new Capsule(a, b, l.Radius));
        }
        return shapes;
    }

    /// <summary>One step of DT seconds, AT of the way through the frame: the targets go from where they
    /// were the frame before to where they are.</summary>
    private void Move(float dt, List<Capsule> shapes, float at)
    {
        float keep = Mathf.Exp(-Drag * dt);
        float scale = _lastDt > 0f ? dt / _lastDt : 1f;        // the same speed when the steps change length
        _lastDt = dt;
        foreach (var chain in _chains)
        {
            var top = chain[0].Was.Lerp(chain[0].Target, at);
            (chain[0].Position, chain[0].Previous) = (top, top);    // on the hips
            for (int r = 1; r < chain.Length; r++)
            {
                var p = chain[r];
                var moved = (p.Position - p.Previous) * keep * scale;
                p.Previous = p.Position;
                p.Position += moved + Vector3.Down * Gravity * dt * dt;
                p.Position += (p.Was.Lerp(p.Target, at) - p.Position) * (1f - Mathf.Exp(-p.PullRate * dt));
            }
        }
        for (int pass = 0; pass < Passes; pass++)
        {
            for (int i = 0; i < _chains.Count; i++)
            {
                var chain = _chains[i];
                for (int r = 0; r + 1 < chain.Length; r++)
                    Keep(chain[r], chain[r + 1], chain[r].Target.DistanceTo(chain[r + 1].Target), exact: true);
                var next = _chains[(i + 1) % _chains.Count];
                for (int r = 1; _joined[i] && r < chain.Length && r < next.Length; r++)
                    Keep(chain[r], next[r], chain[r].Target.DistanceTo(next[r].Target) * Stretch, exact: false);
            }
            foreach (var chain in _chains)
                for (int r = 1; r + 1 < chain.Length; r++)
                    Straighten(chain[r - 1], chain[r], chain[r + 1]);
            for (int s = 0; s < shapes.Count; s++)
                Collide(s, shapes[s]);
        }
    }

    /// <summary>Takes out part of the bend at B, between A above and C below: B goes towards the middle of
    /// A and C, and they the other way, the lighter more, so the three stay where they were on the whole. A
    /// point of the top row does not move: a push at the knee swings the cloth above out from the hips.</summary>
    private static void Straighten(Point a, Point b, Point c)
    {
        if (b.Bend <= 0f)
            return;
        var bend = a.Position + c.Position - 2f * b.Position;
        float light = a.Light + 4f * b.Light + c.Light;
        if (light <= 0f)
            return;
        var fix = bend * (b.Bend / light);
        b.Position += fix * (2f * b.Light);
        a.Position -= fix * a.Light;
        c.Position -= fix * c.Light;
    }

    /// <summary>Puts A and B their distance apart; not EXACT: only no further. The lighter moves more; a
    /// point of the top row not at all.</summary>
    private static void Keep(Point a, Point b, float length, bool exact)
    {
        var d = b.Position - a.Position;
        float now = d.Length(), light = a.Light + b.Light;
        if (now < 1e-6f || light <= 0f || (!exact && now <= length))
            return;
        var fix = d * ((now - length) / now / light);
        a.Position += fix * a.Light;
        b.Position -= fix * b.Light;
    }

    /// <summary>Calls DO with each part of the grid that collides: its points, the edges between them and its
    /// cells' middles, always in the same order.</summary>
    private void Parts(System.Action<int, Point[]> @do)
    {
        int k = 0;
        for (int i = 0; i < _chains.Count; i++)
        {
            var chain = _chains[i];
            var next = _chains[(i + 1) % _chains.Count];
            for (int r = 1; r < chain.Length; r++)
            {
                @do(k++, [chain[r]]);
                @do(k++, [chain[r - 1], chain[r]]);
                if (_joined[i] && r < next.Length)
                {
                    @do(k++, [chain[r], next[r]]);
                    @do(k++, [chain[r - 1], chain[r], next[r - 1], next[r]]);
                }
            }
        }
    }

    /// <summary>Pushes the grid out of capsule S: each part to the capsule's radius and the cloth's, or to
    /// where it was at rest if that is nearer (cloth that lies on the leg at rest stays there, not pushed
    /// off it each step and pulled back).</summary>
    private void Collide(int s, Capsule shape)
    {
        float reach = shape.R + Radius;
        float[] clear = _clear[s];
        Parts((k, parts) => Out(shape, Mathf.Min(reach, clear[k]), parts));
    }

    /// <summary>Moves the points (those not on the top row) so their middle is REACH from the capsule's axis,
    /// straight out from the hips, level: cloth in front of a thigh goes forward, cloth beside it out to the
    /// side, as a skirt is pushed. The nearest way out instead takes cloth just inside a leg's line round
    /// to the inner side, and opens the skirt over the leg. Either way turns smoothly as the cloth moves;
    /// a way that depends on which side the cloth was on before flips, and the cloth jumps.</summary>
    private void Out(Capsule shape, float reach, params Point[] points)
    {
        var middle = Vector3.Zero;
        foreach (var p in points)
            middle += p.Position;
        middle /= points.Length;
        var start = middle;
        if ((middle - Closest(shape.A, shape.B, middle)).LengthSquared() >= reach * reach)
            return;
        var outward = new Vector3(middle.X - _centre.X, 0f, middle.Z - _centre.Z);
        if (outward.LengthSquared() < 1e-8f)
            return;
        outward = outward.Normalized();
        for (int k = 0; k < 4; k++)                     // along OUTWARD to where the capsule ends: its side, or its round end
        {
            var w = middle - Closest(shape.A, shape.B, middle);
            float b = w.Dot(outward), c = w.LengthSquared() - reach * reach;
            if (c >= -1e-7f)
                break;
            middle += outward * (-b + Mathf.Sqrt(b * b - c));
        }
        var push = middle - start;
        float light = 0f;
        foreach (var p in points)
            light += p.Light;
        if (light <= 0f)
            return;
        push *= points.Length / light;          // the middle moves by PUSH: the lighter points further, the top row not
        foreach (var p in points)
            p.Position += push * p.Light;
    }

    private static Vector3 Closest(Vector3 a, Vector3 b, Vector3 p)
    {
        var ab = b - a;
        float t = Mathf.Clamp((p - a).Dot(ab) / Mathf.Max(ab.LengthSquared(), 1e-9f), 0f, 1f);
        return a + ab * t;
    }

    /// <summary>Turns each bone of each chain, from the top down, to point at its point below; the last,
    /// at the hem, carries nothing and keeps its turn.</summary>
    private void Turn(Skeleton3D skeleton, Transform3D world)
    {
        var toSkeleton = world.AffineInverse();
        foreach (var chain in _chains)
        {
            int parent = skeleton.GetBoneParent(chain[0].Bone);
            var above = parent >= 0 ? skeleton.GetBoneGlobalPose(parent) : Transform3D.Identity;
            for (int r = 0; r + 1 < chain.Length; r++)
            {
                int bone = chain[r].Bone;
                var global = above * skeleton.GetBoneRest(bone);
                var now = global.Basis * skeleton.GetBoneRest(chain[r + 1].Bone).Origin;
                var want = toSkeleton * chain[r + 1].Position - global.Origin;
                if (now.LengthSquared() > 1e-12f && want.LengthSquared() > 1e-12f)
                {
                    var turn = new Quaternion(now.Normalized(), want.Normalized());
                    var basis = new Basis(turn) * global.Basis;
                    global.Basis = basis;
                    skeleton.SetBonePoseRotation(bone, (above.Basis.Inverse() * basis).Orthonormalized().GetRotationQuaternion());
                }
                above = global;
            }
        }
    }
}
