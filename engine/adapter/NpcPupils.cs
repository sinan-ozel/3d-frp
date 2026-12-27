using System;
using System.Collections.Generic;
using System.Linq;
using Godot;

namespace NpcWorld.Adapter;

/// <summary>
/// Opens and closes an NPC's pupils with the light at its eyes (docs/formats/eyes.md, The pupil).
///
/// A few times a second it adds up the light falling on the eyes from every light in the scene, in lux:
/// a point or spot light's candela (<see cref="AssetLoader.LumensPerEnergy"/>) over the distance squared,
/// within its range and, for a spot, its cone; a directional light's energy as lux. Shadows are not
/// counted. The pupil's radius over the iris's goes from the eye's widest (pupil_range's second
/// number), at <see cref="DarkLux"/> and below, to its narrowest at <see cref="BrightLux"/> and above,
/// evenly in the logarithm of the light between: a candle-lit room leaves the pupils wide, daylight
/// narrows them. It narrows in about <see cref="NarrowSeconds"/> and widens in about
/// <see cref="WidenSeconds"/>, as eyes do, and drifts a little all the time (hippus).
/// </summary>
public partial class NpcPupils : Node
{
    public const float DarkLux = 20f, BrightLux = 20000f;
    public const float NarrowSeconds = 0.3f, WidenSeconds = 1.5f;
    private const float Every = 0.2f;                       // seconds between measures of the light
    private const float Drift = 0.01f, DriftHz = 0.3f;      // hippus: how much, how fast

    /// <summary>When set (the viewer's --pupil), every pupil is held at this share of the iris.</summary>
    public static float? Held { get; set; }

    private Skeleton3D _skeleton = null!;
    private string _id = "";
    private int _bone;
    private ShaderMaterial _material = null!;
    private float _narrowest, _widest, _now = -1f, _target, _wait, _time, _phase;

    public float Lux { get; private set; }
    public float Pupil => _now;

    public static NpcPupils Attach(Skeleton3D skeleton, ShaderMaterial material, EyeSurface.EyeSpec spec, string id)
    {
        int bone = skeleton.FindBone("LeftEye");
        var node = new NpcPupils
        {
            Name = "Pupils",
            _id = id,
            _skeleton = skeleton,
            _bone = bone >= 0 ? bone : skeleton.FindBone("Head"),
            _material = material,
            _narrowest = (float)spec.PupilRange[0],
            _widest = (float)spec.PupilRange[1],
            _phase = GD.Randf() * Mathf.Tau,
        };
        skeleton.AddChild(node);
        return node;
    }

    /// <summary>The pupil, as a share of the iris, that LUX asks for.</summary>
    public float For(float lux)
    {
        float s = Mathf.Clamp((Mathf.Log(Math.Max(lux, 1e-3f)) - Mathf.Log(DarkLux)) / (Mathf.Log(BrightLux) - Mathf.Log(DarkLux)), 0f, 1f);
        return _widest - (_widest - _narrowest) * s;
    }

    public override void _Process(double delta)
    {
        float dt = (float)delta;
        _time += dt;
        _wait -= dt;
        if (_wait <= 0f || _now < 0f)
        {
            _wait = Every;
            Lux = LuxAt(_skeleton.ToGlobal(_skeleton.GetBoneGlobalPose(Math.Max(_bone, 0)).Origin));
            _target = For(Lux);
            if (_now < 0f)
            {
                _now = _target;                                 // no easing in at the start
                GD.Print($"  {_id}: {Lux:0} lux at the eyes, the pupil {_now:0.00} of the iris");
            }
        }
        float tau = _target < _now ? NarrowSeconds : WidenSeconds;
        _now += (_target - _now) * (1f - Mathf.Exp(-dt / tau));
        float shown = Held ?? Mathf.Clamp(_now + Drift * Mathf.Sin(Mathf.Tau * DriftHz * _time + _phase), _narrowest, _widest);
        _material.SetShaderParameter("pupil", shown);
    }

    /// <summary>The light at POINT from every light in the scene, in lux; shadows not counted.</summary>
    public float LuxAt(Vector3 point)
    {
        float lux = 0f;
        foreach (var light in Lights(GetTree()))
        {
            if (!GodotObject.IsInstanceValid(light) || !light.IsVisibleInTree())
                continue;
            if (light is DirectionalLight3D)
            {
                lux += light.LightEnergy;
                continue;
            }
            var to = point - light.GlobalPosition;
            float d = Math.Max(to.Length(), 0.05f);
            float range = light is OmniLight3D o ? o.OmniRange : ((SpotLight3D)light).SpotRange;
            if (d >= range)
                continue;
            float window = 1f - Mathf.Pow(d / range, 4);
            float candela = light.LightEnergy * AssetLoader.LumensPerEnergy / (4f * Mathf.Pi);
            float e = candela / (d * d) * window * window;
            if (light is SpotLight3D spot)
            {
                float angle = Mathf.RadToDeg((-spot.GlobalBasis.Z).AngleTo(to));
                e *= Mathf.Clamp((spot.SpotAngle - angle) / 2f, 0f, 1f);     // a soft edge of about two degrees
            }
            lux += e;
        }
        return lux;
    }

    private static readonly List<Light3D> Found = [];
    private static ulong _foundAt = ulong.MaxValue;

    /// <summary>Every light in the scene, found again at most once a second.</summary>
    private static List<Light3D> Lights(SceneTree tree)
    {
        ulong now = Time.GetTicksMsec();
        if (_foundAt == ulong.MaxValue || now - _foundAt > 1000)
        {
            Found.Clear();
            Found.AddRange(AssetLoader.Walk(tree.Root).OfType<Light3D>());
            _foundAt = now;
        }
        return Found;
    }
}
