using System.Collections.Generic;
using System.IO;
using System.Linq;
using Godot;
using YamlDotNet.Serialization;
using YamlDotNet.Serialization.NamingConventions;

namespace NpcWorld.Adapter;

/// <summary>How one soft bone swings: an entry of &lt;group&gt;/skeleton/soft_bones.yaml.</summary>
public sealed class SoftBone
{
    /// <summary>Swings per second when left alone: higher is stiffer.</summary>
    public float Frequency { get; set; }
    /// <summary>How fast the swing dies: 0 never, 1 without swinging back.</summary>
    public float Damping { get; set; }
    /// <summary>The furthest the bone gets from its place, in metres.</summary>
    public float Limit { get; set; }
}

/// <summary>A garment's change to a soft bone's swing (garment.yaml `soft:`): what it gives replaces the group's.</summary>
public sealed class SoftChange
{
    public float? Frequency { get; set; }
    public float? Damping { get; set; }
    public float? Limit { get; set; }

    public SoftBone On(SoftBone s) =>
        new() { Frequency = Frequency ?? s.Frequency, Damping = Damping ?? s.Damping, Limit = Limit ?? s.Limit };
}

/// <summary>
/// Makes the soft bones (breasts, buttocks) swing as the body moves (docs/formats/sliders.md, Swing).
///
/// Each bone is a weight on a damped spring, whose other end is where the animation puts the bone.
/// It is worked out in the world, so walking, turning and falling swing it too. It only moves the
/// bone, after the animation and before the skin is drawn; skin, garments and collision shapes follow.
/// </summary>
public partial class NpcSoft : SkeletonModifier3D
{
    private const double Step = 1.0 / 240.0;   // seconds: the same swing at any frame rate
    private const float Depth = 0.5f;          // of the swing, to the front and back: the ribs are in the way
    private const float Jump = 0.5f;           // metres in one frame: the NPC was put elsewhere, not moved

    private sealed class State
    {
        public int Bone;
        public SoftBone Spring = null!;
        public Vector3 Position, Velocity, Target;
        public bool Started;
    }

    private static readonly IDeserializer Yaml = new DeserializerBuilder()
        .WithNamingConvention(UnderscoredNamingConvention.Instance).Build();
    private readonly List<State> _bones = [];

    /// <summary>How far each bone is from its place now, in metres, in its parent's frame.</summary>
    public Dictionary<string, Vector3> Offsets { get; } = new();

    /// <summary>Reads the group's soft_bones.yaml and hangs the springs on the skeleton. Null when the
    /// group has no such file, or clothes hold every bone in it: then nothing swings.</summary>
    /// <param name="held">The bones that stay still: <see cref="BonesUnder"/> garments that do not swing.</param>
    /// <param name="changes">How worn garments change a bone's swing (a push-up holds the breasts firmer).</param>
    public static NpcSoft? Attach(Skeleton3D skeleton, string group, IReadOnlySet<string> held,
                                  IReadOnlyDictionary<string, SoftChange>? changes = null)
    {
        var file = Path.Combine(group, "skeleton", "soft_bones.yaml");
        if (!File.Exists(file))
            return null;
        Dictionary<string, SoftBone>? springs;
        try
        {
            springs = Yaml.Deserialize<Dictionary<string, SoftBone>>(File.ReadAllText(file));
        }
        catch (YamlDotNet.Core.YamlException e)
        {
            throw new InvalidDataException($"{file}: {e.Message}");
        }
        var soft = new NpcSoft { Name = "Soft" };
        foreach (var (name, spring) in springs ?? [])
        {
            int bone = skeleton.FindBone(name);
            if (bone < 0 || skeleton.GetBoneParent(bone) < 0)
                throw new InvalidDataException($"{file}: the group's skeleton has no bone '{name}' with a parent");
            if (spring is null || spring.Frequency <= 0f || spring.Damping < 0f || spring.Limit <= 0f)
                throw new InvalidDataException($"{file}: {name} needs a frequency and a limit above 0, and a damping of 0 or more");
            if (!held.Contains(name))
                soft._bones.Add(new State { Bone = bone, Spring = changes?.GetValueOrDefault(name)?.On(spring) ?? spring });
        }
        if (soft._bones.Count == 0)
        {
            soft.Free();
            return null;
        }
        skeleton.AddChild(soft);
        return soft;
    }

    private const float Lies = 0.1f;           // of a vertex's weight: less is only the cloth's edge near the bone

    /// <summary>The bones a garment lies on: those that carry some vertex of it by more than <see cref="Lies"/>.</summary>
    public static HashSet<string> BonesUnder(Node garment, Skeleton3D skeleton)
    {
        var found = new HashSet<string>();
        foreach (var mesh in AssetLoader.Walk(garment).OfType<MeshInstance3D>().Where(m => m.Skin is not null))
            for (int s = 0; s < mesh.Mesh.GetSurfaceCount(); s++)
            {
                var arrays = mesh.Mesh.SurfaceGetArrays(s);
                var binds = arrays[(int)Mesh.ArrayType.Bones].AsInt32Array();
                var weights = arrays[(int)Mesh.ArrayType.Weights].AsFloat32Array();
                foreach (var bind in binds.Where((_, i) => weights[i] > Lies).Distinct())
                {
                    var name = mesh.Skin.GetBindName(bind);       // the importer binds by bone index
                    found.Add(string.IsNullOrEmpty(name) ? skeleton.GetBoneName(mesh.Skin.GetBindBone(bind)) : name);
                }
            }
        return found;
    }

    public override void _ProcessModificationWithDelta(double delta)
    {
        if (GetSkeleton() is not { } skeleton)
            return;
        foreach (var s in _bones)
        {
            var target = skeleton.GlobalTransform * skeleton.GetBoneGlobalPose(s.Bone).Origin;
            if (!s.Started || target.DistanceTo(s.Target) > Jump)
            {
                (s.Position, s.Velocity, s.Target, s.Started) = (target, Vector3.Zero, target, true);
                continue;
            }
            if (delta > 0)
                Swing(s, target, Mathf.Min(delta, 0.1));
            s.Target = target;
            var frame = skeleton.GlobalTransform.Basis * skeleton.GetBoneGlobalPose(skeleton.GetBoneParent(s.Bone)).Basis;
            var offset = frame.Inverse() * (s.Position - target);
            offset.Z *= Depth;
            float far = offset.Length();
            if (far > 1e-6f)
                offset *= s.Spring.Limit * Mathf.Tanh(far / s.Spring.Limit) / far;     // slows down towards the limit
            Offsets[skeleton.GetBoneName(s.Bone)] = offset;
            skeleton.SetBonePosePosition(s.Bone, skeleton.GetBonePosePosition(s.Bone) + offset);
        }
    }

    /// <summary>Moves the weight for delta seconds, while its target goes from where it was to where it is.</summary>
    private static void Swing(State s, Vector3 target, double delta)
    {
        int steps = Mathf.Max(1, (int)System.Math.Ceiling(delta / Step - 1e-6));
        float dt = (float)(delta / steps), w = Mathf.Tau * s.Spring.Frequency;
        var moving = (target - s.Target) / (float)delta;
        for (int i = 1; i <= steps; i++)
        {
            var at = s.Target.Lerp(target, i / (float)steps);
            s.Velocity += (w * w * (at - s.Position) + 2f * s.Spring.Damping * w * (moving - s.Velocity)) * dt;
            s.Position += s.Velocity * dt;
        }
    }
}
