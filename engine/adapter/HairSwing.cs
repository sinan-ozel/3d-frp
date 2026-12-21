using System.Collections.Generic;
using System.Linq;
using Godot;

namespace NpcWorld.Adapter;

/// <summary>
/// Swings the chains of a hair (docs/formats/hair.md, Swinging): bones named Hair_&lt;where&gt;_a, _b, ...
/// from the head down, the last at the tip. Godot's SpringBoneSimulator3D moves them; they collide
/// with a sphere on the head and capsules on the neck, the upper back, shoulder to shoulder, the back down to the waist, and the breasts, so the hair
/// lies on the body instead of going through it.
/// </summary>
public static class HairSwing
{
    private const float Stiffness = 1.5f;     // how fast a chain of Bones bones goes back to where the clip puts it
    private const int Bones = 4;              // a chain with more bones has each held stiffer, as much as it has more
                                              // (a long braid of ten would otherwise fly out behind)
    private const float Drag = 0.55f;         // how fast its swing dies
    private const float Gravity = 0.05f;      // metres a second: the hair hangs already, this keeps it down
    private const float Radius = 0.012f;      // of each joint, against the collision shapes

    /// <summary>Hangs the chains among BONES on the skeleton. Null if there are none.</summary>
    public static SpringBoneSimulator3D? Attach(Skeleton3D skeleton, IEnumerable<string> bones)
    {
        var chains = bones.Where(b => b.StartsWith("Hair_"))
            .GroupBy(b => b[..b.LastIndexOf('_')])
            .Select(g => g.OrderBy(b => b, System.StringComparer.Ordinal).ToList())
            .Where(c => c.Count >= 2)
            .ToList();
        if (chains.Count == 0)
            return null;
        var sim = new SpringBoneSimulator3D { Name = "HairSwing", SettingCount = chains.Count };
        for (int i = 0; i < chains.Count; i++)
        {
            sim.SetRootBoneName(i, chains[i][0]);
            sim.SetEndBoneName(i, chains[i][^1]);
            sim.SetExtendEndBone(i, false);
            sim.SetCenterFrom(i, SpringBoneSimulator3D.CenterFrom.WorldOrigin);
            sim.SetStiffness(i, Stiffness * Mathf.Max(1f, (chains[i].Count - 1) / (float)Bones));
            sim.SetDrag(i, Drag);
            sim.SetGravity(i, Gravity);
            sim.SetGravityDirection(i, Vector3.Down);
            sim.SetRadius(i, Radius);
            sim.SetEnableAllChildCollisions(i, true);
        }
        skeleton.AddChild(sim);
        Sphere(sim, skeleton, "Head", 0.095f, new Vector3(0, 0.08f, -0.01f));
        Capsule(sim, skeleton, "Neck", 0.055f, 0.16f, new Vector3(0, 0.04f, 0), Vector3.Zero);
        // across the top of the back, from shoulder to shoulder
        Capsule(sim, skeleton, "UpperChest", 0.07f, 0.38f, new Vector3(0, 0.2f, -0.03f), new Vector3(0, 0, Mathf.Pi / 2));
        Capsule(sim, skeleton, "UpperChest", 0.11f, 0.34f, new Vector3(0, 0.05f, -0.01f), Vector3.Zero);
        // the middle and small of the back, for hair that hangs to the waist: forward of the bone, its back on the skin
        Capsule(sim, skeleton, "Chest", 0.085f, 0.34f, new Vector3(0, 0.02f, 0.06f), Vector3.Zero);
        // the breasts, for braids that hang in front of the shoulders: their bones are at their middles
        Sphere(sim, skeleton, "LeftBreast", 0.06f, Vector3.Zero);
        Sphere(sim, skeleton, "RightBreast", 0.06f, Vector3.Zero);
        return sim;
    }

    private static void Sphere(SpringBoneSimulator3D sim, Skeleton3D skeleton, string bone, float radius, Vector3 at)
    {
        if (skeleton.FindBone(bone) < 0)
            return;
        sim.AddChild(new SpringBoneCollisionSphere3D { BoneName = bone, Radius = radius, PositionOffset = at });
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
