using System.Collections.Generic;
using System.IO;
using System.Linq;
using Godot;
using YamlDotNet.Serialization;
using YamlDotNet.Serialization.NamingConventions;

namespace NpcWorld.Adapter;

/// <summary>
/// An NPC file, npc/&lt;name&gt;.yaml: its group, and which of the group's parts and textures make up
/// the character, by short name (docs/folder_structure.md, An NPC file). All parts come from the one
/// group, in whichever pack defines or extends it: body: ecorche is &lt;group&gt;/bodies/ecorche.
/// </summary>
public sealed class NpcSpec
{
    public string Group { get; set; } = "";
    public string Body { get; set; } = "";
    public string? Head { get; set; }
    public string? Skin { get; set; }
    public string? Face { get; set; }
    public string? Eyes { get; set; }
    /// <summary>A hairstyle of the group, such as ponytail, or a hairstyle and a look of its own colours,
    /// such as ponytail/two_tone_ponytail (docs/formats/hair.md).</summary>
    public string? Hair { get; set; }
    /// <summary>The hair's colour, a name in any pack's hair_colours/, such as auburn: needed with a
    /// hairstyle alone, not with a look.</summary>
    public string? HairColour { get; set; }
    /// <summary>The clip to play, a file name in &lt;group&gt;/animations without .glb. Default: idle_talkingphone_loop.</summary>
    public string? Animation { get; set; }
    /// <summary>A facial clip to loop over the body clip: a file name in core/animations/face without
    /// .glb (docs/formats/face_clips.md). Its sound, the same name with .wav or .ogg, plays with it.</summary>
    public string? FaceAnimation { get; set; }
    /// <summary>Slider values, -1 to 1, by name (docs/formats/sliders.md): the shape keys the group's
    /// sliders put on every head, body and garment, and the collision shapes and masses they change.
    /// A part without a slider's shape key ignores it. Change them later with <see cref="Npc.SetSlider"/>.</summary>
    public Dictionary<string, float>? Sliders { get; set; }
    /// <summary>What the NPC wears at first: garments of the group and their look, such as
    /// jeans/blue_jeans, and overlays, such as leggings/black_leggings or in a colour of the palette,
    /// leggings (navy) or tights (tan, 40%) (docs/formats/garments.md). Two in one slot are an error.</summary>
    public List<string>? InitialOutfit { get; set; }
    /// <summary>How deep the shading over the lids is, 0 (none, the default) to 1: the upper lid up into
    /// its fold, and a little under the lower lid, as the head's lids.png marks them (docs/formats/sliders.md,
    /// The lids). Not make-up: the shadow a fold and a deep-set eye make, which the face's texture may lack.</summary>
    public float? LidShade { get; set; }
    /// <summary>The lids' shading's hue in degrees: 0 red, 20 a warm brown (the default), 280 violet.</summary>
    public float? LidHue { get; set; }
}

/// <summary>
/// Builds an NPC from its parts (docs/folder_structure.md, Groups; docs/design.md, Seam contract).
///
/// The body brings the skeleton. The head is skinned to the bones from Neck up; those bones take
/// their rest poses from the head, so the head keeps its own shape and sits on the body's neck.
/// Both meshes end at the group's neck contract's seam points (docs/formats/neck_contract.md),
/// weighted fully to Neck at identical positions in the neck's frame, so they meet without a gap.
/// A head brings its own eyeballs. An `eyes` entry hangs the group's eyeball on the eye bones as
/// well, for heads without their own.
/// </summary>
public static class Npc
{
    private static readonly IDeserializer Yaml = new DeserializerBuilder()
        .WithNamingConvention(UnderscoredNamingConvention.Instance)
        .Build();

    public static Node3D Load(AssetLoader loader, string id)
    {
        var file = loader.Folder(id) + ".yaml";
        if (!File.Exists(file))
            throw new FileNotFoundException($"Missing NPC file: {file}");
        var spec = Yaml.Deserialize<NpcSpec>(File.ReadAllText(file))
                   ?? throw new InvalidDataException($"{file} is empty");
        foreach (var part in new[] { spec.Body, spec.Head, spec.Skin, spec.Face, spec.Eyes })
            if (part is not null && part.Contains('/'))
                throw new InvalidDataException($"{file}: '{part}' is a path. Name the group once and the parts " +
                                               $"within it, such as group: {Segment(part, 2)} and body: {part.Split('/')[^1]}");
        if (string.IsNullOrWhiteSpace(spec.Group))
            throw new InvalidDataException($"{file}: no group");
        if (string.IsNullOrWhiteSpace(spec.Body))
            throw new InvalidDataException($"{file}: no body");
        try
        {
            var groups = Groups.Scan(loader.RepoRoot);
            var p = new PartPaths(
                groups.Folder(spec.Group),
                groups.Part(spec.Group, "bodies", spec.Body),
                spec.Head is null ? null : groups.Part(spec.Group, "heads", spec.Head),
                spec.Skin is null ? null : groups.Part(spec.Group, "skins", spec.Skin),
                spec.Face is null ? null : groups.Part(spec.Group, "faces", spec.Face),
                spec.Eyes is null ? null : groups.Part(spec.Group, "eyes", spec.Eyes));
            var outfit = new Outfit();
            var hair = spec.Hair is null ? null : Hair.Load(groups, spec.Group, spec.Hair, spec.HairColour);
            if (spec.Hair is null && spec.HairColour is not null)
                throw new InvalidDataException("hair_colour without hair");
            foreach (var garment in spec.InitialOutfit ?? [])
                outfit.Equip(groups, spec.Group, garment);
            return Build(loader, spec, p, outfit, hair, id);
        }
        catch (InvalidDataException e)
        {
            throw new InvalidDataException($"{file}: {e.Message}");
        }
    }

    private static string Segment(string path, int i) => path.Split('/') is var s && s.Length > i ? s[i] : "<name>";

    /// <summary>Where the NPC's group and parts are on disk.</summary>
    private sealed record PartPaths(string Group, string Body, string? Head, string? Skin, string? Face, string? Eyes);

    private static Node3D Build(AssetLoader loader, NpcSpec spec, PartPaths p, Outfit outfit, Hair? hair, string id)
    {
        var root = loader.LoadGlb(Path.Combine(p.Body, "mesh.glb"));
        root.Name = id.Replace('/', '_');
        if (p.Skin is not null)
            loader.ApplyTextureSet(root, p.Skin);
        Detail.Apply(loader, root);                     // the body only, so far: before the garments
        var bodyMeshes = AssetLoader.Walk(root).OfType<MeshInstance3D>().ToList();
        Overlays(loader, bodyMeshes, outfit);
        var skeleton = SkeletonOf(root, p.Body);
        var physics = new NpcPhysics { Name = "Physics" };
        physics.Collect(root);
        var bones = new NpcBones { Name = "Bones" };
        bones.Collect(root);
        foreach (var mesh in AssetLoader.Walk(root).OfType<MeshInstance3D>())
            if (mesh.HasMeta("extras") && mesh.GetMeta("extras").AsGodotDictionary() is { } extras && extras.ContainsKey(Eased))
                root.SetMeta(Eased, extras[Eased]);
        float eyeScale = 1f;
        var held = Dress(loader, root, skeleton, spec, outfit, Path.Combine(p.Body, "mesh.glb"), id);

        if (p.Head is not null)
        {
            var head = loader.LoadGlb(Path.Combine(p.Head, "mesh.glb"));
            if (p.Face is not null)
            {
                loader.ApplyTextureSet(head, p.Face);
                if (FaceFront.Apply(loader, head, p.Head, p.Face) is { } front)
                    GD.Print($"  {id}: {front}");
            }
            Detail.Apply(loader, head);
            if (spec.LidShade is > 0f)
                ShadeLids(loader, head, p.Head, spec, id);
            var headSkeleton = SkeletonOf(head, p.Head);
            foreach (var m in AssetLoader.Walk(head).OfType<MeshInstance3D>())
                if (m.HasMeta("extras") && m.GetMeta("extras").AsGodotDictionary() is var x && x.ContainsKey("eye_scale"))
                    eyeScale = (float)x["eye_scale"].AsDouble();     // the head's eye size over the group eyeball's
            if (p.Skin is not null && p.Face is not null)
            {
                var done = NeckBlend.Apply(loader.Cache, AssetLoader.Walk(root).OfType<MeshInstance3D>(), p.Skin + ".png",
                                           AssetLoader.Walk(head).OfType<MeshInstance3D>(), headSkeleton, p.Face + ".png");
                if (done is null)
                    GD.PushWarning($"{id}: the head or the body has no neck_strip in its mesh.glb, so their skins are not blended. Import it again.");
                else
                    GD.Print($"  {id}: {done}");
            }
            physics.Collect(head);
            bones.Collect(head);
            AttachHead(skeleton, headSkeleton, p.Head);
            head.QueueFree();
        }
        if (hair is not null)
            Wear(loader, skeleton, hair);
        if (p.Eyes is not null)
            AttachEyes(loader, skeleton, p, eyeScale);
        root.AddChild(physics);
        physics.Build(skeleton);
        root.AddChild(bones);
        bones.Build(skeleton, physics);
        GD.Print($"  {id}: {bones.Summary}");
        NpcSoft.Attach(skeleton, p.Group, held, SoftChanges(outfit));
        Shape(root, outfit);
        ApplySliders(root, spec, id);
        Animate(loader, root, skeleton, spec, p.Group, id);
        AnimateFace(loader, root, skeleton, spec, id);
        NpcEyes.Attach(skeleton, root);
        return root;
    }

    /// <summary>Draws the overlays over the body, each a pass of its own over the skin
    /// (GeometryInstance3D.MaterialOverlay, then NextPass): see-through where their texture is.</summary>
    private static void Overlays(AssetLoader loader, List<MeshInstance3D> body, Outfit outfit)
    {
        if (outfit.Overlays.Count == 0)
            return;
        Material? first = null;
        StandardMaterial3D? last = null;
        foreach (var o in outfit.Overlays)
        {
            var pass = new StandardMaterial3D
            {
                AlbedoTexture = loader.Texture(o.Texture + ".png"),
                AlbedoColor = new Color(o.Tint ?? Colors.White, o.Opacity),
                Transparency = BaseMaterial3D.TransparencyEnum.Alpha,
                Roughness = OverlayRoughness,
            };
            if (loader.Texture(o.Texture + ".normal.png") is { } normal)
            {
                pass.NormalEnabled = true;
                pass.NormalTexture = normal;
            }
            if (last is null) first = pass;
            else last.NextPass = pass;
            last = pass;
        }
        foreach (var mesh in body)
            mesh.MaterialOverlay = first;
    }

    private const float OverlayRoughness = 0.85f;            // cloth: duller than skin

    /// <summary>Shades the lids: a pass over the head that multiplies its colour, by its lids.png, towards
    /// a dark colour of the NPC's hue (LidShade, LidHue). Multiplied, the skin's own detail stays.</summary>
    private static void ShadeLids(AssetLoader loader, Node3D head, string headFolder, NpcSpec spec, string id)
    {
        if (loader.Texture(Path.Combine(headFolder, Lids)) is not { } mask)
        {
            GD.PushWarning($"{id}: the head has no {Lids} to shade the lids by: ./run sliders refresh makes it");
            return;
        }
        var hue = Color.FromHsv(Mathf.PosMod(spec.LidHue ?? LidHueDefault, 360f) / 360f, LidSaturation, LidValue);
        foreach (var mesh in AssetLoader.Walk(head).OfType<MeshInstance3D>())
        {
            // a head split by FaceFront has the head's UVs, which the mask is in, in CUSTOM0
            bool split = mesh.HasMeta(FaceFront.SplitMeta);
            var pass = new ShaderMaterial
            {
                Shader = split ? LidShaderSplit ??= new Shader { Code = LidCode.Replace("texture(mask, UV)", "texture(mask, head_uv)")
                                                                     .Replace("void fragment()", LidVertex + "void fragment()") }
                               : LidShader ??= new Shader { Code = LidCode }
            };
            pass.SetShaderParameter("mask", mask);
            pass.SetShaderParameter("tint", new Vector3(hue.R, hue.G, hue.B));
            pass.SetShaderParameter("shade", Mathf.Clamp(spec.LidShade ?? 0f, 0f, 1f));
            mesh.MaterialOverlay = pass;
        }
    }

    private const string Lids = "lids.png";
    private const float LidHueDefault = 20f;
    private const float LidSaturation = 0.45f, LidValue = 0.45f;   // the colour the skin is taken to at lid_shade 1
    private static Shader? LidShader, LidShaderSplit;
    private const string LidVertex = "varying vec2 head_uv;\nvoid vertex() { head_uv = CUSTOM0.xy; }\n";
    private const string LidCode = """
        shader_type spatial;
        render_mode blend_mul, unshaded, depth_draw_never, cull_back;
        uniform sampler2D mask : hint_default_black, filter_linear_mipmap;
        uniform vec3 tint;
        uniform float shade;
        void fragment() {
            ALBEDO = mix(vec3(1.0), tint, texture(mask, UV).r * shade);
        }
        """;

    /// <summary>Puts the garments on the body's skeleton and takes off the skin they cover. Returns the
    /// soft bones that garments without `swing` lie on: those stay still, or the skin would swing
    /// through the cloth.</summary>
    private static HashSet<string> Dress(AssetLoader loader, Node3D root, Skeleton3D skeleton, NpcSpec spec, Outfit outfit, string bodyFile, string id)
    {
        var body = AssetLoader.Walk(root).OfType<MeshInstance3D>().First();
        var covered = new CoveredSkin();
        var held = new HashSet<string>();
        var mesh = body.Mesh as ArrayMesh;
        int triangles = mesh?.SurfaceGetArrayIndexLen(0) / 3 ?? 0, vertices = mesh?.SurfaceGetArrayLen(0) ?? 0;
        foreach (var garment in outfit.Garments)
        {
            var worn = loader.LoadGlb(Path.Combine(garment.Folder, "mesh.glb"));
            loader.ApplyTextureSet(worn, garment.Texture);
            if ((CoverFit.Always || !covered.Add(worn, spec.Body, triangles, vertices)) && mesh is { } && mesh.GetSurfaceCount() == 1)
            {
                var (hidden, tuck) = CoverFit.For(loader, bodyFile, body, worn, garment.Folder);
                covered.Add(hidden, tuck);
            }
            if (!garment.Swing)
                held.UnionWith(NpcSoft.BonesUnder(worn, SkeletonOf(worn, garment.Id)));
            var own = SkeletonOf(worn, garment.Id);
            var added = AddOwnBones(own, skeleton, $"garment {garment.Id}");
            MoveMeshes(worn, own, skeleton);
            worn.Free();
            DrapeCloth.Attach(skeleton, added, "DrapeCloth_" + garment.Id.Split('/')[0], garment.Flare, garment.Hold);
            SleeveSwing.Attach(skeleton, added, "SleeveSwing_" + garment.Id.Split('/')[0]);
        }
        skeleton.Position += Vector3.Up * covered.Sole;          // stand on the soles, not in the floor
        if (!covered.Apply(body))
            GD.PushWarning($"{id}: the body '{spec.Body}' is not one mesh of one surface: its covered skin is left on");
        return held;
    }

    /// <summary>Puts the hair on the skeleton: it is skinned to the head and the bones under it, and to
    /// chains of its own that swing (<see cref="HairSwing"/>), which are added to the skeleton.</summary>
    private static void Wear(AssetLoader loader, Skeleton3D skeleton, Hair hair)
    {
        var worn = loader.LoadGlb(Path.Combine(hair.Folder, "mesh.glb"));
        loader.ApplyTextureSet(worn, hair.Texture, hair.Tint);
        Dull(worn);
        var own = SkeletonOf(worn, hair.Id);
        var added = AddOwnBones(own, skeleton, $"hair {hair.Id}");
        MoveMeshes(worn, own, skeleton);
        worn.Free();
        HairSwing.Attach(skeleton, added);
    }

    /// <summary>Hair shines less than its GLB says: many strands scatter the light. Its roughness map,
    /// if it has one, breaks this up strand by strand.</summary>
    private static void Dull(Node3D hair)
    {
        foreach (var mi in AssetLoader.Walk(hair).OfType<MeshInstance3D>())
            for (int i = 0; i < mi.GetSurfaceOverrideMaterialCount(); i++)
                if (mi.GetSurfaceOverrideMaterial(i) is BaseMaterial3D mat)
                {
                    mat.Roughness = HairRoughness;
                    mat.MetallicSpecular = HairSpecular;
                }
    }

    private const float HairRoughness = 0.8f;                // the GLBs say 0.6
    private const float HairSpecular = 0.3f;                 // Godot's default is 0.5

    /// <summary>Adds the bones of a hair's or garment's own skeleton that the body's does not have, such as
    /// the chains that swing, under the bones they hang on. Returns their names.</summary>
    private static List<string> AddOwnBones(Skeleton3D own, Skeleton3D skeleton, string what)
    {
        var added = new List<string>();
        for (int i = 0; i < own.GetBoneCount(); i++)
        {
            var name = own.GetBoneName(i);
            if (skeleton.FindBone(name) >= 0)
                continue;
            var parent = skeleton.FindBone(own.GetBoneName(own.GetBoneParent(i)));
            if (parent < 0)
                throw new InvalidDataException($"{what}: its bone {name} hangs on one the skeleton does not have");
            int b = skeleton.GetBoneCount();
            skeleton.AddBone(name);
            skeleton.SetBoneParent(b, parent);
            skeleton.SetBoneRest(b, own.GetBoneRest(i));
            skeleton.ResetBonePose(b);
            added.Add(name);
        }
        return added;
    }

    private const string FaceClips = "core/animations/face";

    /// <summary>
    /// Loops the NPC's facial clip (core/animations/face/&lt;name&gt;.glb) on a second AnimationPlayer,
    /// so it plays over the body clip. The clip animates ARKit shape weights by name; each track is
    /// re-aimed at every mesh of the NPC with that shape key. The clip's sound, if there is one, plays
    /// from the head in the same animation, so the two stay in step.
    /// </summary>
    private static void AnimateFace(AssetLoader loader, Node3D root, Skeleton3D skeleton, NpcSpec spec, string id)
    {
        if (spec.FaceAnimation is null)
            return;
        var file = Path.Combine(loader.Folder(FaceClips), spec.FaceAnimation + ".glb");
        if (!File.Exists(file))
        {
            GD.PushWarning($"{id}: no facial clip {file}");
            return;
        }
        var scene = AssetLoader.ReadGlb(file);
        var source = AssetLoader.Walk(scene).OfType<AnimationPlayer>().FirstOrDefault();
        var name = source?.GetAnimationList().FirstOrDefault();
        if (name is null)
        {
            GD.PushWarning($"{id}: {file} has no animation");
            scene.Free();
            return;
        }
        var src = source!.GetAnimation(name);
        var meshes = AssetLoader.Walk(root).OfType<MeshInstance3D>().ToList();
        var clip = new Animation { Length = src.Length, LoopMode = Godot.Animation.LoopModeEnum.Linear };
        int shapes = 0;
        for (int t = 0; t < src.GetTrackCount(); t++)
        {
            if (src.TrackGetType(t) != Godot.Animation.TrackType.BlendShape)
                continue;
            var shape = src.TrackGetPath(t).GetConcatenatedSubNames();
            bool found = false;
            foreach (var mesh in meshes.Where(m => m.FindBlendShapeByName(shape) >= 0))
            {
                int k = clip.AddTrack(Godot.Animation.TrackType.BlendShape);
                clip.TrackSetPath(k, new NodePath($"{root.GetPathTo(mesh)}:{shape}"));
                for (int key = 0; key < src.TrackGetKeyCount(t); key++)
                    clip.BlendShapeTrackInsertKey(k, src.TrackGetKeyTime(t, key), (float)src.TrackGetKeyValue(t, key));
                found = true;
            }
            shapes += found ? 1 : 0;
        }
        scene.Free();

        var sound = new[] { ".wav", ".ogg" }.Select(x => Path.ChangeExtension(file, x)).FirstOrDefault(File.Exists);
        if (sound is not null && skeleton.FindBone("Head") >= 0)
        {
            var mouth = new BoneAttachment3D { Name = "Head_attachment_voice", BoneName = "Head" };
            skeleton.AddChild(mouth);
            var voice = new AudioStreamPlayer3D { Name = "Voice" };
            mouth.AddChild(voice);
            AudioStream stream = sound.EndsWith(".wav") ? AudioStreamWav.LoadFromFile(sound) : AudioStreamOggVorbis.LoadFromFile(sound);
            int a = clip.AddTrack(Godot.Animation.TrackType.Audio);
            clip.TrackSetPath(a, root.GetPathTo(voice));
            clip.AudioTrackInsertKey(a, 0, stream);
        }
        var library = new AnimationLibrary();
        library.AddAnimation(spec.FaceAnimation, clip);
        var player = new AnimationPlayer { Name = "FacePlayer" };
        player.AddAnimationLibrary("", library);
        root.AddChild(player);
        player.Play(spec.FaceAnimation);
        GD.Print($"  {id}: face clip {spec.FaceAnimation}, {shapes} shapes{(sound is null ? "" : ", with sound")}");
    }

    /// <summary>Sets the NPC file's sliders, and those its garments change (<see cref="Shape"/>).</summary>
    private static void ApplySliders(Node3D root, NpcSpec spec, string id)
    {
        var sliders = spec.Sliders ?? [];
        foreach (var (name, value) in sliders)
            if (!SetSlider(root, name, value))
                GD.PushWarning($"{id}: no part has the slider '{name}'");
        foreach (var name in ShapedBy(root).Keys.Select(k => k.AsString()).Where(n => !sliders.ContainsKey(n)))
            if (!SetSlider(root, name, 0f))
                GD.PushWarning($"{id}: a garment changes the slider '{name}', which no part has");
    }

    private const string Shaped = "shaped";                   // on the NPC: what its garments add to its sliders

    /// <summary>Stores what the worn garments add to the sliders (garment.yaml `shape:`, summed): a push-up
    /// adds breast_lift. <see cref="SetSlider"/> adds it to the NPC's own value; taking the garment off
    /// (a new outfit) gives back her own shape.</summary>
    private static void Shape(Node3D root, Outfit outfit)
    {
        var shaped = new Godot.Collections.Dictionary();
        foreach (var g in outfit.Garments)
            foreach (var (slider, by) in g.Shape ?? new Dictionary<string, float>())
                shaped[slider] = (shaped.TryGetValue(slider, out var was) ? (float)was.AsDouble() : 0f) + by;
        root.SetMeta(Shaped, shaped);
    }

    private static Godot.Collections.Dictionary ShapedBy(Node3D npc) =>
        npc.HasMeta(Shaped) ? npc.GetMeta(Shaped).AsGodotDictionary() : new Godot.Collections.Dictionary();

    /// <summary>The worn garments' changes to the soft bones' swing (garment.yaml `soft:`); a later garment's win.</summary>
    private static Dictionary<string, SoftChange> SoftChanges(Outfit outfit)
    {
        var changes = new Dictionary<string, SoftChange>();
        foreach (var g in outfit.Garments)
            foreach (var (bone, change) in g.Soft ?? new Dictionary<string, SoftChange>())
                changes[bone] = change;
        return changes;
    }

    /// <summary>
    /// Sets a slider of an NPC that <see cref="Load"/> made, at any time, -1 to 1: the shape key
    /// of its name takes the positive part and the one named name_minus the negative, on every head,
    /// body and garment that has them; the collision shapes and masses follow, and so do the bones
    /// that sliders move (<see cref="NpcBones"/>: `height`, the breast and buttock bones). The body's
    /// extras may say that a slider counts for less as another goes up (`eased`): muscle tone takes
    /// off fat, so `weight` adds less to a toned man. Returns whether any part has the slider.
    /// </summary>
    public static bool SetSlider(Node3D npc, string name, float value)
    {
        var values = npc.HasMeta(Values) ? npc.GetMeta(Values).AsGodotDictionary() : new Godot.Collections.Dictionary();
        values[name] = value = Mathf.Clamp(value, -1f, 1f);
        npc.SetMeta(Values, values);
        var eased = npc.HasMeta(Eased) ? npc.GetMeta(Eased).AsGodotDictionary() : new Godot.Collections.Dictionary();
        bool found = SetKeys(npc, name, Ease(name, value));
        foreach (var (other, by) in eased)                    // the sliders this one eases
            if (other.AsString() != name && by.AsGodotDictionary().ContainsKey(name) && values.ContainsKey(other))
                SetKeys(npc, other.AsString(), Ease(other.AsString(), (float)values[other].AsDouble()));
        return found;

        float Ease(string slider, float v)
        {
            if (v > 0f && eased.TryGetValue(slider, out var by))
                foreach (var (other, share) in by.AsGodotDictionary())
                    if (values.TryGetValue(other, out var at))
                        v -= value_(slider) * (float)share.AsDouble() * Mathf.Max((float)at.AsDouble(), 0f);
            return v;
        }
        float value_(string slider) => (float)values[slider].AsDouble();
    }

    private const string Values = "sliders";                  // on the NPC: its sliders' values
    private const string Eased = "eased";                     // and which sliders count for less as others go up

    private static bool SetKeys(Node3D npc, string name, float value)
    {
        if (ShapedBy(npc).TryGetValue(name, out var by))       // what the garments add, within the slider's ends
            value = Mathf.Clamp(value + (float)by.AsDouble(), -1f, 1f);
        bool found = false;
        foreach (var mesh in AssetLoader.Walk(npc).OfType<MeshInstance3D>())
        {
            int more = mesh.FindBlendShapeByName(name), less = mesh.FindBlendShapeByName(name + "_minus");
            if (more >= 0)
                mesh.SetBlendShapeValue(more, Mathf.Max(value, 0f));
            if (less >= 0)
                mesh.SetBlendShapeValue(less, Mathf.Max(-value, 0f));
            found |= more >= 0 || less >= 0;
        }
        if (npc.GetNodeOrNull<NpcPhysics>("Physics") is { } physics)
            found |= physics.SetSlider(name, value);
        if (npc.GetNodeOrNull<NpcBones>("Bones") is { } bones)
            found |= bones.SetSlider(name, value);
        return found;
    }

    /// <summary>
    /// The group's animations (&lt;group&gt;/animations/*.glb, docs/formats/group_skeleton.md), all
    /// on the group's skeleton, which every body and head in the group shares: an AnimationPlayer
    /// with one clip per file, re-aimed at this NPC's skeleton. Plays the NPC's `animation`, from a
    /// random point so that a room of NPCs does not move in step.
    /// </summary>
    private static void Animate(AssetLoader loader, Node3D root, Skeleton3D skeleton, NpcSpec spec, string group, string id)
    {
        var folder = Path.Combine(group, "animations");
        if (!Directory.Exists(folder))
            return;
        var files = Directory.GetFiles(folder, "*.glb").OrderBy(f => f).ToList();
        var target = root.GetPathTo(skeleton).ToString();
        var bones = string.Join(",", Enumerable.Range(0, skeleton.GetBoneCount()).Select(skeleton.GetBoneName));
        var library = loader.Cache.Share($"clips {loader.Cache.Hash(files)} {target} {bones}", () => Clips(files, skeleton, target));
        var player = new AnimationPlayer { Name = "AnimationPlayer" };
        player.AddAnimationLibrary("", library);
        root.AddChild(player);
        var play = spec.Animation ?? "idle_talkingphone_loop";
        if (!library.HasAnimation(play))
        {
            GD.PushWarning($"{id}: no animation '{play}' in {folder}");
            return;
        }
        if (spec.InPlace)
        {
            var own = new AnimationLibrary();                  // the shared clip stays as it is
            own.AddAnimation(play, OnTheSpot(library.GetAnimation(play)));
            player.AddAnimationLibrary("in_place", own);
            play = $"in_place/{play}";
        }
        player.Play(play);
        player.Seek(GD.Randf() * player.GetAnimation(play).Length, true);
    }

    /// <summary>A copy of CLIP with the drift across the floor taken out of its position tracks: each key
    /// moved back by its share of the way from the first key to the last (x and z; y, the bob, stays).</summary>
    private static Animation OnTheSpot(Animation clip)
    {
        var copy = (Animation)clip.Duplicate();
        for (int t = 0; t < copy.GetTrackCount(); t++)
        {
            int n = copy.TrackGetKeyCount(t);
            if (copy.TrackGetType(t) != Godot.Animation.TrackType.Position3D || n < 2)
                continue;
            var first = (Vector3)copy.TrackGetKeyValue(t, 0);
            var last = (Vector3)copy.TrackGetKeyValue(t, n - 1);
            var drift = new Vector3(last.X - first.X, 0f, last.Z - first.Z);
            double t0 = copy.TrackGetKeyTime(t, 0), span = copy.TrackGetKeyTime(t, n - 1) - t0;
            if (span <= 0 || drift.Length() < 0.05f)
                continue;
            for (int k = 0; k < n; k++)
                copy.TrackSetKeyValue(t, k, (Vector3)copy.TrackGetKeyValue(t, k) - drift * (float)((copy.TrackGetKeyTime(t, k) - t0) / span));
        }
        return copy;
    }

    /// <summary>One clip per file, aimed at the bones of a skeleton at this path from the NPC's root.
    /// Every NPC with the same path and bones shares them.</summary>
    private static AnimationLibrary Clips(List<string> files, Skeleton3D skeleton, string target)
    {
        var library = new AnimationLibrary();
        foreach (var file in files)
        {
            var scene = AssetLoader.ReadGlb(file);
            var source = AssetLoader.Walk(scene).OfType<AnimationPlayer>().FirstOrDefault();
            foreach (var name in source?.GetAnimationList() ?? System.Array.Empty<string>())
            {
                var clip = (Animation)source!.GetAnimation(name).Duplicate();
                for (int t = clip.GetTrackCount() - 1; t >= 0; t--)
                {
                    var bone = clip.TrackGetPath(t).GetConcatenatedSubNames();
                    if (string.IsNullOrEmpty(bone) || skeleton.FindBone(bone) < 0)
                        clip.RemoveTrack(t);
                    else
                        clip.TrackSetPath(t, new NodePath($"{target}:{bone}"));
                }
                if (name.EndsWith("_loop"))
                    clip.LoopMode = Godot.Animation.LoopModeEnum.Linear;
                library.AddAnimation(Path.GetFileNameWithoutExtension(file), clip);
            }
            scene.Free();
        }
        return library;
    }

    private static Skeleton3D SkeletonOf(Node root, string id) =>
        AssetLoader.Walk(root).OfType<Skeleton3D>().FirstOrDefault()
        ?? throw new InvalidDataException($"{id}: mesh.glb has no skeleton");

    /// <summary>Head bones below its root (Neck) set the body's rests; the head mesh moves over.</summary>
    private static void AttachHead(Skeleton3D body, Skeleton3D head, string id)
    {
        var rootName = head.GetBoneName(head.GetParentlessBones()[0]);
        if (body.FindBone(rootName) < 0)
            throw new InvalidDataException($"{id}: the body has no bone '{rootName}' to attach the head to");
        for (int i = 0; i < head.GetBoneCount(); i++)
        {
            var name = head.GetBoneName(i);
            if (name == rootName)
                continue;
            var b = body.FindBone(name);
            if (b < 0)
            {
                b = body.GetBoneCount();
                body.AddBone(name);
                body.SetBoneParent(b, body.FindBone(head.GetBoneName(head.GetBoneParent(i))));
            }
            body.SetBoneRest(b, head.GetBoneRest(i));
        }
        body.ResetBonePoses();
        MoveMeshes(head, head, body);
    }

    /// <summary>Moves the meshes under a node onto another skeleton, bound to its bones by name.</summary>
    private static void MoveMeshes(Node from, Skeleton3D old, Skeleton3D body)
    {
        foreach (var mesh in AssetLoader.Walk(from).OfType<MeshInstance3D>().ToList())
        {
            var skin = new Skin();
            for (int k = 0; k < mesh.Skin.GetBindCount(); k++)
            {
                var name = mesh.Skin.GetBindName(k);
                if (string.IsNullOrEmpty(name))
                    name = old.GetBoneName(mesh.Skin.GetBindBone(k));
                skin.AddNamedBind(name, mesh.Skin.GetBindPose(k));
            }
            mesh.GetParent().RemoveChild(mesh);
            mesh.Owner = null;
            mesh.Transform = Transform3D.Identity;
            body.AddChild(mesh);
            mesh.Skin = skin;
            mesh.Skeleton = mesh.GetPathTo(body);
        }
    }

    /// <summary>The group's eyeballs: &lt;group&gt;/reference/eyes/mesh.glb, on the eye bones.</summary>
    private static void AttachEyes(AssetLoader loader, Skeleton3D skeleton, PartPaths p, float scale)
    {
        var eyes = loader.LoadGlb(Path.Combine(p.Group, "reference", "eyes", "mesh.glb"));
        loader.ApplyTextureSet(eyes, p.Eyes!);
        foreach (var side in new[] { "LeftEye", "RightEye" })
        {
            var mesh = AssetLoader.Walk(eyes).OfType<MeshInstance3D>().FirstOrDefault(m => m.Name == side);
            if (mesh is null || skeleton.FindBone(side) < 0)
                continue;
            var attachment = new BoneAttachment3D { Name = side + "_attachment", BoneName = side };
            skeleton.AddChild(attachment);
            mesh.GetParent().RemoveChild(mesh);
            mesh.Owner = null;
            mesh.Transform = Transform3D.Identity.Scaled(Vector3.One * scale);
            attachment.AddChild(mesh);
        }
        eyes.QueueFree();
    }
}
