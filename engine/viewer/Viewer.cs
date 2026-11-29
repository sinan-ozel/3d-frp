using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Threading;
using Godot;
using NpcWorld.Adapter;

namespace NpcWorld.Viewer;

/// <summary>
/// The viewer: one interior seen through a fourth wall, with an orbit camera and live reload.
///
/// Mouse: left-drag orbits, right- or middle-drag pans, wheel zooms. R resets the camera.
/// User arguments (after "--"):
///   --interior=testbed/interiors/test_room
///   --screenshot=path.png   render, save and quit
///   --frames=N              frames to wait before the screenshot (default 60)
///   --yaw=deg --pitch=deg --distance=m   starting camera
///   --trace                 print rigid body positions 10 times a second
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

    private FileSystemWatcher? _watcher;
    private int _dirty;
    private long _lastChangeTicks;
    private string? _screenshot;
    private int _framesLeft;

    public override void _Ready()
    {
        foreach (var a in OS.GetCmdlineUserArgs())
        {
            var kv = a.TrimStart('-').Split('=', 2);
            _args[kv[0]] = kv.Length > 1 ? kv[1] : "true";
        }
        _repoRoot = Path.GetFullPath(Path.Combine(ProjectSettings.GlobalizePath("res://"), ".."));
        _loader = new AssetLoader(Path.Combine(_repoRoot, "packs"));
        _interiorId = _args.GetValueOrDefault("interior", _interiorId);
        if (_args.TryGetValue("yaw", out var y)) _yaw = Mathf.DegToRad(float.Parse(y));
        if (_args.TryGetValue("pitch", out var p)) _pitch = Mathf.DegToRad(float.Parse(p));
        if (_args.TryGetValue("distance", out var d)) _distance = float.Parse(d);
        _screenshot = _args.GetValueOrDefault("screenshot");
        _framesLeft = int.Parse(_args.GetValueOrDefault("frames", "60"));

        AddChild(new WorldEnvironment { Environment = MakeEnvironment() });
        _camera = new Camera3D { Fov = 55, Current = true };
        AddChild(_camera);
        UpdateCamera();

        LoadInterior();
        if (_screenshot is null)
            WatchPacks();
    }

    private static Godot.Environment MakeEnvironment() => new()
    {
        BackgroundMode = Godot.Environment.BGMode.Color,
        BackgroundColor = new Color(0.07f, 0.07f, 0.08f),
        // All light comes from glTF lights in .glb files. No ambient fill, no sky, no baked lighting.
        AmbientLightSource = Godot.Environment.AmbientSource.Disabled,
        ReflectedLightSource = Godot.Environment.ReflectionSource.Disabled,
        TonemapMode = Godot.Environment.ToneMapper.Agx,
        SsaoEnabled = true,
        SsilEnabled = true,
        GlowEnabled = true,
        // Real-time global illumination bounces that light around the room. Nothing is baked.
        SdfgiEnabled = true,
        SdfgiUseOcclusion = true,
        SdfgiBounceFeedback = 0.9f,       // light keeps bouncing between walls, floor and ceiling
        SdfgiEnergy = 1.3f,
    };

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
        _watcher = new FileSystemWatcher(Path.Combine(_repoRoot, "packs"))
        {
            IncludeSubdirectories = true,
            NotifyFilter = NotifyFilters.FileName | NotifyFilters.LastWrite | NotifyFilters.Size,
        };
        FileSystemEventHandler mark = (_, _) =>
        {
            Interlocked.Exchange(ref _lastChangeTicks, DateTime.UtcNow.Ticks);
            Interlocked.Exchange(ref _dirty, 1);
        };
        _watcher.Changed += mark;
        _watcher.Created += mark;
        _watcher.Deleted += mark;
        _watcher.Renamed += (s, e) => mark(s, e);
        _watcher.EnableRaisingEvents = true;
    }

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

        if (_screenshot is not null && --_framesLeft <= 0)
        {
            var path = Path.GetFullPath(Path.Combine(_repoRoot, _screenshot));
            Directory.CreateDirectory(Path.GetDirectoryName(path)!);
            GetViewport().GetTexture().GetImage().SavePng(path);
            GD.Print($"Screenshot: {path} (camera at {_camera.GlobalPosition}, looking at {_target})");
            _screenshot = null;
            GetTree().Quit();
        }
    }

    private int _physicsTick;

    /// <summary>--trace prints every rigid body's position 10 times a second.</summary>
    public override void _PhysicsProcess(double delta)
    {
        if (_interior is null || !_args.ContainsKey("trace") || _physicsTick++ % 6 != 0)
            return;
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

    public override void _UnhandledInput(InputEvent e)
    {
        if (_screenshot is not null)
            return;                         // a scripted capture must not follow the desktop mouse
        switch (e)
        {
            case InputEventMouseMotion m when (m.ButtonMask & MouseButtonMask.Left) != 0:
                _yaw -= m.Relative.X * 0.006f;
                _pitch = Mathf.Clamp(_pitch + m.Relative.Y * 0.006f, Mathf.DegToRad(-85), Mathf.DegToRad(85));
                break;
            case InputEventMouseMotion m when (m.ButtonMask & (MouseButtonMask.Right | MouseButtonMask.Middle)) != 0:
                var basis = _camera.GlobalTransform.Basis;
                _target += (-basis.X * m.Relative.X + basis.Y * m.Relative.Y) * 0.0015f * _distance;
                break;
            case InputEventMouseButton { Pressed: true, ButtonIndex: MouseButton.WheelUp }:
                _distance = Mathf.Max(0.3f, _distance * 0.9f);
                break;
            case InputEventMouseButton { Pressed: true, ButtonIndex: MouseButton.WheelDown }:
                _distance = Mathf.Min(40f, _distance * 1.1f);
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
