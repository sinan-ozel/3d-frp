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
    /// <summary>The clip to play, a file name in &lt;group&gt;/animations without .glb. Default: idle_talkingphone_loop.</summary>
    public string? Animation { get; set; }
    /// <summary>A facial clip to loop over the body clip: a file name in core/animations/face without
    /// .glb (docs/formats/face_clips.md). Its sound, the same name with .wav or .ogg, plays with it.</summary>
    public string? FaceAnimation { get; set; }
    /// <summary>Slider values, 0 to 1, by name: shape keys the group's sliders put on every head and
    /// body (docs/formats/sliders.md). A piece without a slider's shape key ignores it.</summary>
    public Dictionary<string, float>? Sliders { get; set; }
    /// <summary>What the NPC wears at first: garments of the group and their look, such as
    /// jeans/blue_jeans (docs/formats/garments.md). Two in one slot are an error.</summary>
    public List<string>? InitialOutfit { get; set; }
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
            foreach (var garment in spec.InitialOutfit ?? [])
                outfit.Equip(Garment.Load(groups, spec.Group, garment));
            return Build(loader, spec, p, outfit, id);
        }
        catch (InvalidDataException e)
        {
            throw new InvalidDataException($"{file}: {e.Message}");
        }
    }

    private static string Segment(string path, int i) => path.Split('/') is var s && s.Length > i ? s[i] : "<name>";

    /// <summary>Where the NPC's group and parts are on disk.</summary>
    private sealed record PartPaths(string Group, string Body, string? Head, string? Skin, string? Face, string? Eyes);

    private static Node3D Build(AssetLoader loader, NpcSpec spec, PartPaths p, Outfit outfit, string id)
    {
        var root = loader.LoadGlb(Path.Combine(p.Body, "mesh.glb"));
        root.Name = id.Replace('/', '_');
        if (p.Skin is not null)
            AssetLoader.ApplyTextureSet(root, p.Skin);
        var skeleton = SkeletonOf(root, p.Body);
        float eyeScale = 1f;
        Dress(loader, root, skeleton, spec, outfit, id);

        if (p.Head is not null)
        {
            var head = loader.LoadGlb(Path.Combine(p.Head, "mesh.glb"));
            if (p.Face is not null)
                AssetLoader.ApplyTextureSet(head, p.Face);
            var headSkeleton = SkeletonOf(head, p.Head);
            foreach (var m in AssetLoader.Walk(head).OfType<MeshInstance3D>())
                if (m.HasMeta("extras") && m.GetMeta("extras").AsGodotDictionary() is var x && x.ContainsKey("eye_scale"))
                    eyeScale = (float)x["eye_scale"].AsDouble();     // the head's eye size over the group eyeball's
            if (p.Skin is not null && p.Face is not null)
            {
                var faceImage = Image.LoadFromFile(p.Face + ".png");
                var skinImage = Image.LoadFromFile(p.Skin + ".png");
                var face = AssetLoader.Walk(head).OfType<MeshInstance3D>()
                    .Select(m => RingColours(m, SeamOf(m, headSkeleton), faceImage, top: false)).FirstOrDefault(c => c is not null);
                foreach (var mesh in AssetLoader.Walk(root).OfType<MeshInstance3D>().ToList())     // a garment has no seam
                    if (face is not null && SeamOf(mesh, skeleton) is var seam && RingColours(mesh, seam, skinImage, top: true) is { } skin)
                    {
                        TintNeck(mesh, seam, skin, face);
                        GD.Print($"  {id}: neck ring colour, face {Mean(face).ToHtml(false)}, skin {Mean(skin).ToHtml(false)}");
                    }
            }
            AttachHead(skeleton, headSkeleton, p.Head);
            head.QueueFree();
        }
        if (p.Eyes is not null)
            AttachEyes(loader, skeleton, p, eyeScale);
        ApplySliders(root, spec, id);
        Animate(loader, root, skeleton, spec, p.Group, id);
        AnimateFace(loader, root, skeleton, spec, id);
        return root;
    }

    /// <summary>Puts the garments on the body's skeleton and takes off the skin they cover.</summary>
    private static void Dress(AssetLoader loader, Node3D root, Skeleton3D skeleton, NpcSpec spec, Outfit outfit, string id)
    {
        var body = AssetLoader.Walk(root).OfType<MeshInstance3D>().First();
        var covered = new CoveredSkin();
        foreach (var garment in outfit.Garments)
        {
            var worn = loader.LoadGlb(Path.Combine(garment.Folder, "mesh.glb"));
            AssetLoader.ApplyTextureSet(worn, garment.Texture);
            if (!covered.Add(worn, spec.Body))
                GD.PushWarning($"{id}: the garment {garment.Id} was not made for the body '{spec.Body}', which may show through it");
            MoveMeshes(worn, SkeletonOf(worn, garment.Id), skeleton);
            worn.Free();
        }
        if (!covered.Apply(body))
            GD.PushWarning($"{id}: the body '{spec.Body}' has changed since its garments were made, and may show through them. " +
                           $"Run: ./run sliders refresh --group <the folder of {spec.Group}>");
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
        var scene = loader.LoadGlb(file);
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

    /// <summary>Sets each slider's shape key on every mesh of the NPC that has it.</summary>
    private static void ApplySliders(Node3D root, NpcSpec spec, string id)
    {
        if (spec.Sliders is null)
            return;
        var meshes = AssetLoader.Walk(root).OfType<MeshInstance3D>().ToList();
        foreach (var (name, value) in spec.Sliders)
        {
            int found = 0;
            foreach (var mesh in meshes)
            {
                int k = mesh.FindBlendShapeByName(name);
                if (k < 0)
                    continue;
                mesh.SetBlendShapeValue(k, Mathf.Clamp(value, 0f, 1f));
                found++;
            }
            if (found == 0)
                GD.PushWarning($"{id}: no part has the slider '{name}'");
        }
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
        var library = new AnimationLibrary();
        var target = root.GetPathTo(skeleton).ToString();
        foreach (var file in Directory.GetFiles(folder, "*.glb").OrderBy(f => f))
        {
            var scene = loader.LoadGlb(file);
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
        var player = new AnimationPlayer { Name = "AnimationPlayer" };
        player.AddAnimationLibrary("", library);
        root.AddChild(player);
        var play = spec.Animation ?? "idle_talkingphone_loop";
        if (!library.HasAnimation(play))
        {
            GD.PushWarning($"{id}: no animation '{play}' in {folder}");
            return;
        }
        player.Play(play);
        player.Seek(GD.Randf() * library.GetAnimation(play).Length, true);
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

    /// <summary>Where a head or body meets the neck seam: its frame (the Neck bone's rest turned by
    /// the seam's tilt, in which the seam is level) and the seam's height in it.</summary>
    private readonly record struct Seam(Transform3D ToSeam, float Height, float LiftSide, float LiftBack)
    {
        /// <summary>A point in the seam's frame, with the jaw lift taken off its height, so the seam
        /// is level (y = Height). Same formula as tools/importers/human_group.py, jaw_lift.</summary>
        public Vector3 Local(Vector3 world)
        {
            var p = ToSeam * world;
            float th = Mathf.Atan2(p.X, p.Z), c1 = LiftBack / 2;
            p.Y -= c1 * (1 - Mathf.Cos(th)) + (LiftSide - c1) * Mathf.Sin(th) * Mathf.Sin(th);
            return p;
        }
    }

    /// <summary>The seam of a piece from its glTF extras (seam_tilt, seam_height, jaw_lift_side,
    /// jaw_lift_back; docs/formats/neck_contract.md).
    /// Without them: a level seam at the piece's edge.</summary>
    private static Seam? SeamOf(MeshInstance3D mesh, Skeleton3D skeleton)
    {
        var frame = skeleton.GetBoneGlobalRest(skeleton.FindBone("Neck"));
        if (!mesh.HasMeta("extras") || mesh.GetMeta("extras").AsGodotDictionary() is not { } x
            || !x.ContainsKey("seam_tilt") || !x.ContainsKey("seam_height"))
            return null;
        frame.Basis *= new Basis(Vector3.Right, Mathf.DegToRad((float)x["seam_tilt"].AsDouble()));
        float Get(string key) => x.ContainsKey(key) ? (float)x[key].AsDouble() : 0f;
        return new Seam(frame.AffineInverse(), Get("seam_height"), Get("jaw_lift_side"), Get("jaw_lift_back"));
    }

    /// <summary>
    /// Colour around the neck seam, by angle, read from a texture at the UVs of the vertices
    /// 0.5 to 2 cm from the seam into the piece (above it for a head, below it for a body), within
    /// 8 cm of the neck's axis: the skin next to the seam, not the seam's own triangles, a collar or
    /// hair. Per sector, the median by brightness.
    /// </summary>
    private static Color[]? RingColours(MeshInstance3D mesh, Seam? seam, Image image, bool top, int bins = 24)
    {
        if (mesh.Mesh is not ArrayMesh m || m.GetSurfaceCount() == 0)
            return null;
        var arrays = m.SurfaceGetArrays(0);
        var verts = arrays[(int)Mesh.ArrayType.Vertex].AsVector3Array();
        var uvs = arrays[(int)Mesh.ArrayType.TexUV].AsVector2Array();
        if (seam is not { } sm)
            return null;
        var local = verts.Select(sm.Local).ToArray();
        float edge = sm.Height;
        var samples = Enumerable.Range(0, bins).Select(_ => new System.Collections.Generic.List<Color>()).ToArray();
        int w = image.GetWidth(), h = image.GetHeight();
        for (int i = 0; i < verts.Length; i++)
        {
            float inside = top ? edge - local[i].Y : local[i].Y - edge;
            if (inside < 0.005f || inside > 0.02f || new Vector2(local[i].X, local[i].Z).Length() > 0.08f)
                continue;
            var p = image.GetPixel(Mathf.Clamp((int)(uvs[i].X * w), 0, w - 1), Mathf.Clamp((int)(uvs[i].Y * h), 0, h - 1));
            int k = (int)((Mathf.Atan2(local[i].X, local[i].Z) + Mathf.Pi) / (2 * Mathf.Pi) * bins) % bins;
            samples[k].Add(p);
        }
        if (samples.All(s => s.Count == 0))
            return null;
        var median = new Color[bins];
        for (int k = 0; k < bins; k++)
        {
            int d = 0;
            while (samples[(k + d) % bins].Count == 0 && samples[((k - d) % bins + bins) % bins].Count == 0)
                d++;
            var s = samples[(k + d) % bins].Count > 0 ? samples[(k + d) % bins] : samples[((k - d) % bins + bins) % bins];
            median[k] = s.OrderBy(c => c.R + c.G + c.B).ElementAt(s.Count / 2);
        }
        return median;
    }

    /// <summary>
    /// Tints the body's vertices just below the neck seam so that, at the seam, the skin texture's
    /// colour becomes the face texture's colour, fading out over BandMetres. Any face meets any
    /// skin without a colour step (docs/design.md, Seamless skin). Done with vertex colours.
    /// </summary>
    private const float BandMetres = 0.06f;

    private static Color Mean(Color[] c) =>
        new(c.Average(x => x.R), c.Average(x => x.G), c.Average(x => x.B));

    private static void TintNeck(MeshInstance3D mesh, Seam? seam, Color[] skin, Color[] face)
    {
        if (mesh.Mesh is not ArrayMesh source || seam is not { } sm)
            return;
        int bins = skin.Length;
        var ratio = new Color[bins];
        float max = 1f;
        for (int k = 0; k < bins; k++)
        {
            ratio[k] = new Color(Mathf.Clamp(face[k].R / Mathf.Max(skin[k].R, 1e-3f), 0.2f, 5f),
                                 Mathf.Clamp(face[k].G / Mathf.Max(skin[k].G, 1e-3f), 0.2f, 5f),
                                 Mathf.Clamp(face[k].B / Mathf.Max(skin[k].B, 1e-3f), 0.2f, 5f));
            max = Mathf.Max(max, Mathf.Max(ratio[k].R, Mathf.Max(ratio[k].G, ratio[k].B)));
        }
        var overrides = Enumerable.Range(0, source.GetSurfaceCount()).Select(mesh.GetSurfaceOverrideMaterial).ToArray();
        var result = new ArrayMesh { BlendShapeMode = source.BlendShapeMode };     // keep the sliders' shape keys
        for (int b = 0; b < source.GetBlendShapeCount(); b++)
            result.AddBlendShape(source.GetBlendShapeName(b));
        for (int s = 0; s < source.GetSurfaceCount(); s++)
        {
            var arrays = source.SurfaceGetArrays(s);
            var verts = arrays[(int)Mesh.ArrayType.Vertex].AsVector3Array();
            var local = verts.Select(sm.Local).ToArray();
            float ring = sm.Height;
            var colours = new Color[verts.Length];
            for (int i = 0; i < verts.Length; i++)
            {
                float below = ring - local[i].Y;
                float w = Mathf.Clamp(1f - below / BandMetres, 0f, 1f);
                w = w * w * (3 - 2 * w);
                float frac = (Mathf.Atan2(local[i].X, local[i].Z) + Mathf.Pi) / (2 * Mathf.Pi) * bins - 0.5f;
                int k0 = ((int)Mathf.Floor(frac) % bins + bins) % bins;
                var r = ratio[k0].Lerp(ratio[(k0 + 1) % bins], frac - Mathf.Floor(frac));
                colours[i] = new Color(1 + (r.R - 1) * w, 1 + (r.G - 1) * w, 1 + (r.B - 1) * w) / max;
                colours[i].A = 1;
            }
            arrays[(int)Mesh.ArrayType.Color] = colours;
            result.AddSurfaceFromArrays(Mesh.PrimitiveType.Triangles, arrays, source.SurfaceGetBlendShapeArrays(s));
            if (overrides[s] is BaseMaterial3D mat)
            {
                mat.VertexColorUseAsAlbedo = true;
                mat.VertexColorIsSrgb = true;            // ratios are between sRGB texture values
                mat.AlbedoColor *= new Color(max, max, max);
            }
        }
        mesh.Mesh = result;
        for (int s = 0; s < overrides.Length; s++)
            mesh.SetSurfaceOverrideMaterial(s, overrides[s]);
    }

    /// <summary>The group's eyeballs: &lt;group&gt;/reference/eyes/mesh.glb, on the eye bones.</summary>
    private static void AttachEyes(AssetLoader loader, Skeleton3D skeleton, PartPaths p, float scale)
    {
        var eyes = loader.LoadGlb(Path.Combine(p.Group, "reference", "eyes", "mesh.glb"));
        AssetLoader.ApplyTextureSet(eyes, p.Eyes!);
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
