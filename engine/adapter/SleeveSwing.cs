using System.Collections.Generic;
using System.Linq;
using Godot;

namespace NpcWorld.Adapter;

/// <summary>
/// Swings the chains of wide sleeves (docs/formats/garments.md, Wide sleeves): bones named
/// Sleeve_&lt;L|R&gt;&lt;n&gt;_a, _b, ... under the forearms, from where the cloth leaves the arm out to its hem.
/// Godot's SpringBoneSimulator3D moves them, as it does hair (<see cref="HairSwing"/>); they collide with
/// capsules on the hips, the thighs and the trunk, so a sleeve hanging from an arm at the side lies on the
/// hip instead of going through it.
/// </summary>
public static class SleeveSwing
{
    public const string Prefix = "Sleeve_";
    private const float Stiffness = 2.0f;     // how fast a chain goes back to where the forearm puts it
    private const float Drag = 0.5f;          // how fast its swing dies
    private const float Gravity = 0.3f;       // metres a second: the cloth hangs already, this keeps it down
    private const float Radius = 0.015f;      // of each joint, against the collision shapes

    /// <summary>Hangs the chains among BONES on the skeleton. Null if there are none.</summary>
    public static SpringBoneSimulator3D? Attach(Skeleton3D skeleton, IEnumerable<string> bones, string name)
    {
        var chains = bones.Where(b => b.StartsWith(Prefix))
            .GroupBy(b => b[..b.LastIndexOf('_')])
            .Select(g => g.OrderBy(b => b, System.StringComparer.Ordinal).ToList())
            .Where(c => c.Count >= 2)
            .ToList();
        if (chains.Count == 0)
            return null;
        var sim = new SpringBoneSimulator3D { Name = name, SettingCount = chains.Count };
        for (int i = 0; i < chains.Count; i++)
        {
            sim.SetRootBoneName(i, chains[i][0]);
            sim.SetEndBoneName(i, chains[i][^1]);
            sim.SetExtendEndBone(i, false);
            sim.SetCenterFrom(i, SpringBoneSimulator3D.CenterFrom.WorldOrigin);
            sim.SetStiffness(i, Stiffness);
            sim.SetDrag(i, Drag);
            sim.SetGravity(i, Gravity);
            sim.SetGravityDirection(i, Vector3.Down);
            sim.SetRadius(i, Radius);
            sim.SetEnableAllChildCollisions(i, true);
        }
        skeleton.AddChild(sim);
        // the hips, side to side, and the trunk above them
        Capsule(sim, skeleton, "Hips", 0.11f, 0.36f, new Vector3(0, -0.02f, 0), new Vector3(0, 0, Mathf.Pi / 2));
        Capsule(sim, skeleton, "Spine", 0.12f, 0.36f, new Vector3(0, 0.1f, 0), Vector3.Zero);
        // the thighs, along their bones
        foreach (var side in new[] { "Left", "Right" })
            Limb(sim, skeleton, side + "UpperLeg", side + "LowerLeg", 0.085f);
        return sim;
    }

    /// <summary>A capsule on BONE reaching to CHILD's joint, of RADIUS.</summary>
    private static void Limb(SpringBoneSimulator3D sim, Skeleton3D skeleton, string bone, string child, float radius)
    {
        int b = skeleton.FindBone(bone), c = skeleton.FindBone(child);
        if (b < 0 || c < 0)
            return;
        var to = skeleton.GetBoneRest(c).Origin;                 // the child's joint, in the bone's own frame
        // a capsule stands along its +Y: turned to point at the child, centred halfway
        sim.AddChild(new SpringBoneCollisionCapsule3D
        {
            BoneName = bone, Radius = radius, Height = to.Length() + 2 * radius,
            PositionOffset = to / 2, RotationOffset = new Quaternion(Vector3.Up, to.Normalized()),
        });
    }

    private static void Capsule(SpringBoneSimulator3D sim, Skeleton3D skeleton, string bone, float radius, float height,
                                Vector3 at, Vector3 turn)
    {
        if (skeleton.FindBone(bone) < 0)
            return;
        sim.AddChild(new SpringBoneCollisionCapsule3D
        {
            BoneName = bone, Radius = radius, Height = height, PositionOffset = at,
            RotationOffset = Quaternion.FromEuler(turn),
        });
    }
}
