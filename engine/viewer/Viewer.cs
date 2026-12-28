using System;
using System.Globalization;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Linq;
using System.Threading;
using Godot;
using NpcWorld.Adapter;

namespace NpcWorld.Viewer;

/// <summary>
/// The viewer: one interior seen through a fourth wall, with an orbit camera and live reload.
///
/// Mouse: left- or right-drag turns the camera around what it looks at, middle-drag pans, wheel
/// zooms. Arrow keys turn it too. R resets the camera. C toggles clay view (NPCs untextured).
/// Keys 1 to 9 and 0 (10) look at that NPC's neck and face, from the front (numbered as printed
/// on load); with Shift, NPC 11 to 20.
/// J turns the swinging of soft bones and hair off and on. L plays in slow motion, and at normal speed again.
/// User arguments (after "--"):
///   --interior=testbed/interiors/test_room
///   --screenshot=path.png   render, save and quit
///   --frames=N              frames to wait before the screenshot (default 60)
///   --yaw=deg --pitch=deg --distance=m   starting camera
///   --fov=deg               the camera's vertical field of view (default 55); 15 or so with a long --distance is a portrait lens
///   --target=x,y,z          point the camera looks at (default 0,1.2,0)
///   --focus=N               look at NPC N's neck and face, as key N does; --yaw is then relative
///   --eyes                  with --focus: look between the NPC's eyes instead (close-ups of the eyes)
///   --face-on               with --focus: look straight along the Head bone's front, however the clip turns the head
///                           (as tools/face_photo/fit.py draws a head); --yaw and --pitch are then from there
///                           to the NPC's front (0 front, 90 its left side, 180 back)
///   --clay                  start in clay view
///   --sliders=weight=1,belly=-0.5   set these sliders on every NPC, as a game script would
///   --stiff                 start with the soft bones', hair's and hanging cloth's swinging off
///   --seed=N                start the animations at the same moments every time
///   --collisions            show the collision shapes
///   --sweep=build/sweep     photograph every NPC alone, front and back, at each of SweepSettings,
///                           into FOLDER/&lt;npc&gt;/&lt;setting&gt;_front.png, then quit
///   --only=outfit_03,outfit_05   with --sweep: only these NPCs
///   --trace                 print rigid body positions and soft bones' swings 10 times a second
///   --no-compress           keep textures uncompressed (by default they are compressed as they load, S3TC: AssetLoader.Compress)
///   --no-detail             leave out the skin detail map; --detail=strength changes its strength (Detail, default 1)
///   --tonemap=agx           the tone mapper: agx (default), filmic, aces or linear
///   --no-gi                 no real-time global illumination (SDFGI)
///   --saturation=s          the colour adjustment's saturation (1: none); AgX greys skin, more so in bright light
///   --pupil=share           hold every pupil at this share of the iris (0.2 to 0.7), not by the light (NpcPupils)
/// </summary>
public partial class Viewer : Node3D
{
    private string _repoRoot = "";
    private string _interiorId = "testbed/interiors/test_room";
    private AssetLoader _loader = null!;
    private Interior? _interior;
    private Camera3D _camera = null!;

    private Vector3 _target = new(0, 1.2f, 0);
    private float _yaw = Mathf.DegToRad(30), _pitch = Mathf.DegToRad(22), _distance = 7.0f;
    private readonly Dictionary<string, string> _args = new();

    private readonly List<FileSystemWatcher> _watchers = [];
    private int _dirty;
    private long _lastChangeTicks;
    private string? _screenshot;
    private int _framesLeft;

    /// <summary>The slider settings --sweep photographs each NPC at.</summary>
    private static readonly (string Name, (string Slider, float Value)[] Values)[] SweepSettings =
    [
        ("rest", []),
        ("height+1", [("height", 1)]), ("height-1", [("height", -1)]),
        ("weight+1", [("weight", 1)]), ("weight-1", [("weight", -1)]),
        ("tone+1", [("upper_body_tone", 1), ("lower_body_tone", 1)]), ("tone-1", [("upper_body_tone", -1), ("lower_body_tone", -1)]),
        ("breasts+1", [("breasts", 1)]), ("breasts-1", [("breasts", -1)]),
        ("belly+1", [("belly", 1)]), ("belly-1", [("belly", -1)]),
        ("hips_thighs+1", [("hips", 1), ("thighs", 1)]),
        ("all+1", [("height", 1), ("weight", 1), ("upper_body_tone", 1), ("lower_body_tone", 1), ("breasts", 1), ("belly", 1), ("hips", 1), ("thighs", 1)]),
        ("all-1", [("height", -1), ("weight", -1), ("upper_body_tone", -1), ("lower_body_tone", -1), ("breasts", -1), ("belly", -1), ("hips", -1), ("thighs", -1)]),
    ];
    private static readonly string[] SweepSliders = ["height", "weight", "upper_body_tone", "lower_body_tone", "breasts", "belly", "hips", "thighs"];
    private readonly Queue<(int Npc, string Setting, bool Back)> _sweep = new();
    private (int Npc, string Setting, bool Back)? _shot;

    public override void _Ready()
    {
        foreach (var a in OS.GetCmdlineUserArgs())
        {
            var kv = a.TrimStart('-').Split('=', 2);
            _args[kv[0]] = kv.Length > 1 ? kv[1] : "true";
        }
        _repoRoot = Path.GetFullPath(Path.Combine(ProjectSettings.GlobalizePath("res://"), ".."));
        var packErrors = PackCheck.Run(_repoRoot);
        if (packErrors.Count > 0)
        {
            foreach (var e in packErrors)
                GD.PrintErr("Pack error: " + e);
            SetProcess(false);
            SetPhysicsProcess(false);
            SetProcessInput(false);
            SetProcessUnhandledInput(false);
            GetTree().Quit(1);
            return;
        }
        _loader = new AssetLoader(_repoRoot);
        _interiorId = _args.GetValueOrDefault("interior", _interiorId);
        if (!Directory.Exists(Path.Combine(_repoRoot, "packs", _interiorId)) && !Directory.Exists(Path.Combine(_repoRoot, "mods", _interiorId))
            && !Directory.Exists(Path.Combine(_repoRoot, "games", _interiorId)))
        {
            GD.PrintErr($"There is no interior '{_interiorId}'. There are:\n  {string.Join("\n  ", Interiors())}");
            SetProcess(false);
            SetPhysicsProcess(false);
            SetProcessInput(false);
            GetTree().Quit(1);
            return;
        }
        if (_args.TryGetValue("yaw", out var y)) _yaw = Mathf.DegToRad(float.Parse(y));
        if (_args.TryGetValue("pitch", out var p)) _pitch = Mathf.DegToRad(float.Parse(p));
        if (_args.TryGetValue("distance", out var d)) _distance = float.Parse(d);
        if (_args.TryGetValue("target", out var t)) { var xyz = Array.ConvertAll(t.Split(","), float.Parse); _target = new Vector3(xyz[0], xyz[1], xyz[2]); }
        _screenshot = _args.GetValueOrDefault("screenshot");
        _framesLeft = int.Parse(_args.GetValueOrDefault("frames", "60"));

        AddChild(new WorldEnvironment { Environment = MakeEnvironment() });
        _camera = new Camera3D { Fov = _args.TryGetValue("fov", out var fov) ? float.Parse(fov, CultureInfo.InvariantCulture) : 55, Current = true };
        AddChild(_camera);
        UpdateCamera();

        _clay = _args.ContainsKey("clay");
        _stiff = _args.ContainsKey("stiff");
        AssetLoader.Compress = !_args.ContainsKey("no-compress");
        Detail.On = !_args.ContainsKey("no-detail");
        if (_args.TryGetValue("pupil", out var pupil) && float.TryParse(pupil, System.Globalization.CultureInfo.InvariantCulture, out var held))
            NpcPupils.Held = held;
        if (_args.TryGetValue("detail", out var strength) && float.TryParse(strength, System.Globalization.CultureInfo.InvariantCulture, out var s))
            Detail.Strength = s;
        if (_args.TryGetValue("seed", out var seed)) GD.Seed(ulong.Parse(seed));
        GetTree().DebugCollisionsHint = _args.ContainsKey("collisions");
        LoadInterior();
        if (_args.TryGetValue("focus", out var f))
            Focus(int.Parse(f), _args.ContainsKey("yaw") ? _yaw : 0f,
                  _args.ContainsKey("distance") ? _distance : 0.45f, _args.ContainsKey("pitch") ? _pitch : 0f);
        if (_screenshot is null && !_args.ContainsKey("sweep"))
            WatchPacks();
    }

    private Godot.Environment MakeEnvironment() => new()
    {
        BackgroundMode = Godot.Environment.BGMode.Color,
        BackgroundColor = new Color(0.07f, 0.07f, 0.08f),
        // All light comes from glTF lights in .glb files. No ambient fill, no sky, no baked lighting.
        AmbientLightSource = Godot.Environment.AmbientSource.Disabled,
        ReflectedLightSource = Godot.Environment.ReflectionSource.Disabled,
        TonemapMode = _args.GetValueOrDefault("tonemap", "agx") switch
        {
            "filmic" => Godot.Environment.ToneMapper.Filmic,
            "aces" => Godot.Environment.ToneMapper.Aces,
            "linear" => Godot.Environment.ToneMapper.Linear,
            _ => Godot.Environment.ToneMapper.Agx,
        },
        SsaoEnabled = true,
        SsilEnabled = true,
        GlowEnabled = true,
        // Real-time global illumination bounces that light around the room. Nothing is baked.
        SdfgiEnabled = !_args.ContainsKey("no-gi"),
        AdjustmentEnabled = _args.ContainsKey("saturation"),
        AdjustmentSaturation = float.Parse(_args.GetValueOrDefault("saturation", "1"), CultureInfo.InvariantCulture),
        SdfgiUseOcclusion = true,
        SdfgiBounceFeedback = 0.9f,       // light keeps bouncing between walls, floor and ceiling
        SdfgiEnergy = 1.3f,
    };

    /// <summary>The ID of every interior in every pack, for the message when a name is mistyped.</summary>
    private IEnumerable<string> Interiors() =>
        new[] { "packs", "mods", "games" }.Select(f => Path.Combine(_repoRoot, f)).Where(Directory.Exists)
            .SelectMany(root => Directory.GetDirectories(root).Select(pack => Path.Combine(pack, "interiors")).Where(Directory.Exists)
                .SelectMany(Directory.GetDirectories).Select(d => Path.GetRelativePath(root, d).Replace('\\', '/'))).Order();

    private void LoadInterior()
    {
        var sw = Stopwatch.StartNew();
        try
        {
            var next = Interior.Load(_loader, _interiorId);
            _interior?.Root.QueueFree();
            _interior = next;
            AddChild(next.Root);
            GD.Print($"Loaded {_interiorId} in {sw.ElapsedMilliseconds} ms: " +
                     $"{next.PlacementCount} placements, {next.ViewerWalls.Count} viewer walls");
            var npcs = Npcs();
            ApplyClay();
            ApplyStiff();
            foreach (var pair in _args.GetValueOrDefault("sliders", "").Split(',', StringSplitOptions.RemoveEmptyEntries))
            {
                var kv = pair.Split('=', 2);
                foreach (var npc in npcs)
                    Npc.SetSlider((Node3D)npc.GetParent(), kv[0], float.Parse(kv[1], CultureInfo.InvariantCulture));
            }
            for (int i = 0; i < npcs.Count; i++)
            {
                var mass = npcs[i].GetParent().GetNodeOrNull<NpcPhysics>("Physics")?.Mass ?? 0f;
                GD.Print($"  NPC {i + 1}: {npcs[i].GetParent().Name}, {mass:0.0} kg (key {(i >= 10 ? "Shift+" : "")}{(i + 1) % 10})");
            }
            foreach (var n in AssetLoader.Walk(next.Root))
                if (n is Light3D l)
                    GD.Print($"  light {l.GetPath()}: energy {l.LightEnergy:0.###}, shadows {l.ShadowEnabled}");
        }
        catch (Exception e)
        {
            // Keep showing the previous state; a broken edit must not close the viewer.
            GD.PushError($"Could not load {_interiorId}: {e.Message}");
        }
    }

    private void WatchPacks()
    {
        FileSystemEventHandler mark = (_, _) =>
        {
            Interlocked.Exchange(ref _lastChangeTicks, DateTime.UtcNow.Ticks);
            Interlocked.Exchange(ref _dirty, 1);
        };
        foreach (var folder in new[] { "packs", "mods", "games" }.Select(f => Path.Combine(_repoRoot, f)).Where(Directory.Exists))
        {
            var watcher = new FileSystemWatcher(folder)
            {
                IncludeSubdirectories = true,
                NotifyFilter = NotifyFilters.FileName | NotifyFilters.LastWrite | NotifyFilters.Size,
            };
            watcher.Changed += mark;
            watcher.Created += mark;
            watcher.Deleted += mark;
            watcher.Renamed += (s, e) => mark(s, e);
            watcher.EnableRaisingEvents = true;
            _watchers.Add(watcher);
        }
    }

    /// <summary>The watcher's thread can keep the process alive after Quit; stop it first.</summary>
    private void StopWatching()
    {
        foreach (var watcher in _watchers)
        {
            watcher.EnableRaisingEvents = false;
            watcher.Dispose();
        }
        _watchers.Clear();
    }

    public override void _ExitTree() => StopWatching();

    public override void _Process(double delta)
    {
        // Reload once file events have been quiet for 250 ms, so a multi-file write reloads once.
        if (Volatile.Read(ref _dirty) == 1 &&
            DateTime.UtcNow.Ticks - Interlocked.Read(ref _lastChangeTicks) > TimeSpan.TicksPerMillisecond * 250)
        {
            Interlocked.Exchange(ref _dirty, 0);
            LoadInterior();
        }

        UpdateFourthWall();

        if (_args.TryGetValue("sweep", out var sweepFolder) && _interior is not null)
        {
            if (_shot is null && _sweep.Count == 0)
            {
                var all = Npcs();
                var only = _args.GetValueOrDefault("only")?.Split(',');
                for (int i = 0; i < all.Count; i++)
                    if (only is null || only.Contains(all[i].GetParent().Name.ToString()))
                    foreach (var (name, values) in SweepSettings)
                        if (values.Length == 0 || values.Count(v => Npc.SetSlider((Node3D)all[i].GetParent(), v.Slider, 0f)) > 0)   // a man has no breasts slider
                            foreach (var back in new[] { false, true })
                                _sweep.Enqueue((i, name, back));
                _sweep.Enqueue((-1, "", false));
            }
            if (_shot is { } done && --_framesLeft <= 0)
            {
                var npc = Npcs()[done.Npc].GetParent();
                var path = Path.GetFullPath(Path.Combine(_repoRoot, sweepFolder, npc.Name, $"{done.Setting}_{(done.Back ? "back" : "front")}.png"));
                Directory.CreateDirectory(Path.GetDirectoryName(path)!);
                GetViewport().GetTexture().GetImage().SavePng(path);
                if (!done.Back)
                {
                    var s = Npcs()[done.Npc];
                    var top = (s.GlobalTransform * s.GetBoneGlobalPose(s.FindBone("Head")).Origin).Y;
                    var mass = npc.GetNodeOrNull<NpcPhysics>("Physics")?.Mass ?? 0f;
                    GD.Print($"Sweep {npc.Name} {done.Setting}: Head bone at {top:F3} m, mass {mass:F1} kg");
                }
                _shot = null;
            }
            if (_shot is null)
            {
                var next = _sweep.Dequeue();
                if (next.Npc < 0)
                {
                    GD.Print($"Sweep done: {sweepFolder}");
                    _args.Remove("sweep");
                    StopWatching();
                    GetTree().Quit();
                    return;
                }
                var npcs = Npcs();
                for (int i = 0; i < npcs.Count; i++)
                    ((Node3D)npcs[i].GetParent()).Visible = i == next.Npc;
                var root = (Node3D)npcs[next.Npc].GetParent();
                foreach (var slider in SweepSliders)
                    Npc.SetSlider(root, slider, 0f);
                foreach (var (slider, value) in SweepSettings.First(x => x.Name == next.Setting).Values)
                    Npc.SetSlider(root, slider, value);
                var s = npcs[next.Npc];
                var hips = s.GlobalTransform * s.GetBoneGlobalPose(s.FindBone("Hips")).Origin;
                var forward = s.GlobalTransform.Basis.Z;
                _target = new Vector3(hips.X, 0.85f, hips.Z);
                _yaw = Mathf.Atan2(forward.X, forward.Z) + (next.Back ? Mathf.Pi : 0.35f);
                _pitch = 0.05f;
                _distance = 2.1f;
                UpdateCamera();
                _shot = next;
                _framesLeft = 6;
            }
            return;
        }

        if (_screenshot is not null && --_framesLeft <= 0)
        {
            var path = Path.GetFullPath(Path.Combine(_repoRoot, _screenshot));
            Directory.CreateDirectory(Path.GetDirectoryName(path)!);
            GetViewport().GetTexture().GetImage().SavePng(path);
            GD.Print($"Screenshot: {path} (camera at {_camera.GlobalPosition}, looking at {_target})");
            GD.Print($"Video memory: textures {Performance.GetMonitor(Performance.Monitor.RenderTextureMemUsed) / 1048576:F0} MB, " +
                     $"buffers {Performance.GetMonitor(Performance.Monitor.RenderBufferMemUsed) / 1048576:F0} MB, " +
                     $"all {Performance.GetMonitor(Performance.Monitor.RenderVideoMemUsed) / 1048576:F0} MB");
            _screenshot = null;
            StopWatching();
            GetTree().Quit();
        }
    }

    private int _physicsTick;

    /// <summary>--trace prints every rigid body's position 10 times a second, and how far each soft bone has swung.</summary>
    public override void _PhysicsProcess(double delta)
    {
        if (_interior is null || !_args.ContainsKey("trace") || _physicsTick++ % 6 != 0)
            return;
        foreach (var npc in Npcs())
            foreach (var soft in AssetLoader.Walk(npc).OfType<NpcSoft>())
                foreach (var (bone, o) in soft.Offsets)
                    GD.Print($"  t={_physicsTick / 60f:0.0}s {npc.GetParent().Name} {bone}: {o.X * 1000:0} {o.Y * 1000:0} {o.Z * 1000:0} mm");
        foreach (var n in AssetLoader.Walk(_interior.Root))
            if (n is RigidBody3D b && IsInstanceValid(b))
                GD.Print($"  t={_physicsTick / 60f:0.0}s {b.GetParent().Name}: y={b.GlobalPosition.Y:0.000} " +
                         $"vy={b.LinearVelocity.Y:0.00}{(b.Sleeping ? " sleeping" : "")}");
    }

    /// <summary>A viewer wall the camera is outside of is hidden but still casts shadows.</summary>
    private void UpdateFourthWall()
    {
        if (_interior is null)
            return;
        var cam = _camera.GlobalPosition;
        foreach (var wall in _interior.ViewerWalls)
        {
            if (!IsInstanceValid(wall))
                continue;
            var centre = wall.GlobalTransform * wall.GetAabb().GetCenter();
            var d = centre - _interior.Centre;
            var axis = Mathf.Abs(d.X) >= Mathf.Abs(d.Y) && Mathf.Abs(d.X) >= Mathf.Abs(d.Z) ? new Vector3(Mathf.Sign(d.X), 0, 0)
                     : Mathf.Abs(d.Y) >= Mathf.Abs(d.Z) ? new Vector3(0, Mathf.Sign(d.Y), 0)
                     : new Vector3(0, 0, Mathf.Sign(d.Z));
            var outside = (cam - centre).Dot(axis) > 0;
            wall.CastShadow = outside
                ? GeometryInstance3D.ShadowCastingSetting.ShadowsOnly
                : GeometryInstance3D.ShadowCastingSetting.On;
        }
    }

    public override void _Input(InputEvent e)
    {
        if (_screenshot is not null || _args.ContainsKey("sweep"))
            return;                         // a scripted capture must not follow the desktop mouse
        switch (e)
        {
            case InputEventMouseMotion m when (m.ButtonMask & (MouseButtonMask.Left | MouseButtonMask.Right)) != 0:
                Orbit(m.Relative.X * 0.006f, m.Relative.Y * 0.006f);
                break;
            case InputEventMouseMotion m when (m.ButtonMask & MouseButtonMask.Middle) != 0:
                var basis = _camera.GlobalTransform.Basis;
                _target += (-basis.X * m.Relative.X + basis.Y * m.Relative.Y) * 0.0015f * _distance;
                break;
            case InputEventKey { Pressed: true, Keycode: Key.Left }:
                Orbit(-0.15f, 0);
                break;
            case InputEventKey { Pressed: true, Keycode: Key.Right }:
                Orbit(0.15f, 0);
                break;
            case InputEventKey { Pressed: true, Keycode: Key.Up }:
                Orbit(0, 0.1f);
                break;
            case InputEventKey { Pressed: true, Keycode: Key.Down }:
                Orbit(0, -0.1f);
                break;
            case InputEventKey { Pressed: true, Echo: false, Keycode: Key.J }:
                _stiff = !_stiff;
                ApplyStiff();
                return;
            case InputEventKey { Pressed: true, Echo: false, Keycode: Key.L }:
                Engine.TimeScale = Engine.TimeScale < 1.0 ? 1.0 : 0.2;
                GD.Print(Engine.TimeScale < 1.0 ? "Slow motion, a fifth of the speed (L)" : "Normal speed (L)");
                return;
            case InputEventKey { Pressed: true, Keycode: Key.C }:
                _clay = !_clay;
                ApplyClay();
                return;
            case InputEventMouseButton { Pressed: true, ButtonIndex: MouseButton.WheelUp }:
                _distance = Mathf.Max(0.1f, _distance * 0.9f);
                break;
            case InputEventMouseButton { Pressed: true, ButtonIndex: MouseButton.WheelDown }:
                _distance = Mathf.Min(40f, _distance * 1.1f);
                break;
            case InputEventKey { Pressed: true, Keycode: >= Key.Key0 and <= Key.Key9 } k:
                var n = k.Keycode == Key.Key0 ? 10 : (int)(k.Keycode - Key.Key0);
                Focus(n + (k.ShiftPressed ? 10 : 0), 0f, 0.45f, 0f);
                break;
            case InputEventKey { Pressed: true, Keycode: Key.R }:
                _target = new Vector3(0, 1.2f, 0);
                _yaw = Mathf.DegToRad(30); _pitch = Mathf.DegToRad(22); _distance = 7.0f;
                break;
            default:
                return;
        }
        UpdateCamera();
    }

    /// <summary>Turn the camera around the point it looks at (radians; + is right and up).</summary>
    private void Orbit(float right, float up)
    {
        _yaw -= right;
        _pitch = Mathf.Clamp(_pitch + up, Mathf.DegToRad(-85), Mathf.DegToRad(85));
    }

    private bool _stiff;

    /// <summary>Stiff: the soft bones (NpcSoft), hair (HairSwing) and hanging cloth (DrapeCloth) do not swing, to compare with when they do.</summary>
    private void ApplyStiff()
    {
        var soft = Npcs().SelectMany(AssetLoader.Walk).Where(n => n is NpcSoft or DrapeCloth or SpringBoneSimulator3D).Cast<SkeletonModifier3D>().ToList();
        foreach (var s in soft)
            s.Active = !_stiff;
        GD.Print($"Swinging {(_stiff ? "off" : "on")} for {soft.Count} NPCs (J)");
    }

    private bool _clay;
    private readonly StandardMaterial3D _clayMaterial = new() { AlbedoColor = new Color(0.62f, 0.6f, 0.58f), Roughness = 0.8f };

    /// <summary>Clay view: NPCs in plain grey, no textures, so only their shape and shading show.</summary>
    private void ApplyClay()
    {
        foreach (var s in Npcs())
            foreach (var m in AssetLoader.Walk(s).OfType<MeshInstance3D>())
                m.MaterialOverride = _clay ? _clayMaterial : null;
    }

    /// <summary>The NPCs in the interior (their skeletons), in placement order.</summary>
    private List<Skeleton3D> Npcs() =>
        _interior is null ? new() : AssetLoader.Walk(_interior.Root).OfType<Skeleton3D>().Where(s => s.FindBone("Neck") >= 0).ToList();

    /// <summary>Point the camera at NPC n's neck and face; yaw is relative to the NPC's front.</summary>
    private void Focus(int n, float yaw, float distance, float pitch)
    {
        var npcs = Npcs();
        if (n < 1 || n > npcs.Count)
            return;
        var s = npcs[n - 1];
        var neck = s.GlobalTransform * s.GetBoneGlobalPose(s.FindBone("Neck")).Origin;
        var forward = s.GlobalTransform.Basis.Z;
        _target = neck + new Vector3(0, 0.07f, 0);
        int left = s.FindBone("LeftEye"), right = s.FindBone("RightEye");
        if (_args.ContainsKey("eyes") && left >= 0 && right >= 0)
            _target = s.GlobalTransform * ((s.GetBoneGlobalPose(left).Origin + s.GetBoneGlobalPose(right).Origin) / 2);
        if (_args.ContainsKey("face-on") && s.FindBone("Head") is var head && head >= 0)
            forward = (s.GlobalTransform.Basis * s.GetBoneGlobalPose(head).Basis).Z.Normalized();
        _yaw = Mathf.Atan2(forward.X, forward.Z) + yaw;
        _pitch = (_args.ContainsKey("face-on") ? Mathf.Asin(Mathf.Clamp(forward.Y, -1, 1)) : 0) + pitch;
        _distance = distance;
        UpdateCamera();
    }

    private void UpdateCamera()
    {
        var offset = new Vector3(
            Mathf.Cos(_pitch) * Mathf.Sin(_yaw),
            Mathf.Sin(_pitch),
            Mathf.Cos(_pitch) * Mathf.Cos(_yaw)) * _distance;
        _camera.Position = _target + offset;
        _camera.LookAt(_target, Vector3.Up);
    }
}
