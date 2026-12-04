using System;
using System.Collections.Generic;
using System.IO;
using System.IO.MemoryMappedFiles;
using System.Reflection;
using System.Threading;
using System.Threading.Tasks;
using Newtonsoft.Json;
using UnityEngine;
using UnityEngine.Rendering;
using UnityEngine.Rendering.HighDefinition;

public sealed class PreviewBridge : MonoBehaviour
{
    private const int Width = 400;
    private const int Height = 560;
    private const int Header = 16;
    private const int FrameSize = Width * Height * 4;
    private static readonly Vector3 StudioPosition = new Vector3(0, -3500, 0);
    private static string directory;
    private MemoryMappedFile frameMap;
    private MemoryMappedViewAccessor frameView;
    private Camera camera;
    private StudioVolume volume;
    private LightRigFollow rig;
    private GameObject model;
    private CharacterEntity entity;
    private RenderTexture output;
    private Texture2D readbackTexture;
    private readonly byte[] pixels = new byte[FrameSize];
    private View view = new View();
    private float nextPoll;
    private float nextFrame;
    private bool pendingFrame;
    private bool synchronousCapture;
    private bool loading;
    private int sequence;
    private int revision;
    private string posed;
    private string expression;

    [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
    public static void StartPreview()
    {
        directory = Environment.GetEnvironmentVariable("BORDERKEEPER_EDITOR_PREVIEW");
        if (String.IsNullOrEmpty(directory) || !Directory.Exists(directory)) return;
        Application.runInBackground = true;
        var host = new GameObject("Border Keeper Editor Preview");
        DontDestroyOnLoad(host);
        host.AddComponent<PreviewBridge>();
        File.WriteAllText(Path.Combine(directory, "started"), "1");
    }

    private async void Update()
    {
        if (Time.realtimeSinceStartup < nextPoll) return;
        nextPoll = Time.realtimeSinceStartup + 0.035f;
        if (File.Exists(Path.Combine(directory, "stop"))) { Application.Quit(); return; }
        if (Database.instance == null || Snapshot.instance == null || Snapshot.instance.camera == null) return;
        try
        {
            View updatedView = Receive<View>("view");
            if (updatedView != null) view = updatedView;
            if (loading) return;
            Look updatedLook = Receive<Look>("look");
            if (updatedLook == null) return;
            loading = true;
            try
            {
                EnsureStudio();
                await LoadModel(updatedLook.character);
                revision = updatedLook.revision;
                File.Delete(Path.Combine(directory, "error.txt"));
            }
            finally { loading = false; }
        }
        catch (Exception error)
        {
            File.WriteAllText(Path.Combine(directory, "error.txt"), error.ToString());
        }
    }

    private static T Receive<T>(string name) where T : class
    {
        string path = Path.Combine(directory, name + ".json");
        string claimed = Path.Combine(directory, name + ".reading");
        if (!File.Exists(path)) return null;
        try { File.Move(path, claimed); }
        catch (IOException) { return null; }
        try { return JsonConvert.DeserializeObject<T>(File.ReadAllText(claimed)); }
        finally { File.Delete(claimed); }
    }

    private void EnsureStudio()
    {
        if (camera != null) return;
        string map = Environment.GetEnvironmentVariable("BORDERKEEPER_EDITOR_FRAMES");
        frameMap = MemoryMappedFile.CreateOrOpen(map, Header + FrameSize);
        frameView = frameMap.CreateViewAccessor();
        camera = StudioRender.CreateCamera("EditorLiveCamera");
        camera.transform.SetParent(transform, true);
        camera.cullingMask = 1025;
        camera.nearClipPlane = 0.05f;
        camera.farClipPlane = 15f;
        camera.orthographic = true;
        camera.aspect = (float)Width / Height;
        var cameraData = camera.GetComponent<HDAdditionalCameraData>();
        cameraData.clearColorMode = HDAdditionalCameraData.ClearColorMode.Color;
        cameraData.backgroundColorHDR = new Color(0.035f, 0.045f, 0.062f, 1f);
        output = new RenderTexture(Width, Height, 24, RenderTextureFormat.ARGB32, RenderTextureReadWrite.sRGB);
        output.Create();
        volume = new StudioVolume("EditorLiveVolume");
        volume.gameObject.transform.SetParent(transform, true);
        volume.volume.weight = 1f;
        volume.exposure.compensation.Override(0.9f);
        var lightRigs = CharacterCardStudio.GetRigs();
        if (lightRigs.Length != 0)
        {
            var lights = Instantiate(lightRigs[0], transform);
            rig = lights.GetComponent<LightRigFollow>();
            if (rig == null) rig = lights.AddComponent<LightRigFollow>();
            rig.view = camera.transform;
            foreach (var light in lights.GetComponentsInChildren<HDAdditionalLightData>(true))
            {
                light.SetShadowResolutionOverride(true);
                light.SetShadowResolution(256);
            }
        }
        camera.targetTexture = output;
        foreach (var other in Camera.allCameras)
            if (other != camera) other.enabled = false;
        camera.enabled = true;
        synchronousCapture = !SystemInfo.supportsAsyncGPUReadback;
        RenderPipelineManager.endCameraRendering += Capture;
    }

    private async Task LoadModel(CharacterData character)
    {
        EnsureStatuses(character);
        FillFaceDefaults(character.appearance);
        var replacement = Instantiate(Database.instance.GetPrefab("CharacterGirl"), StudioPosition + Vector3.right * 24f,
                                      Quaternion.Euler(0, view.yaw, 0), transform);
        try
        {
            var ai = replacement.GetComponentInChildren<CharacterDungeonAI>();
            if (ai != null) Destroy(ai);
            var actor = replacement.GetComponentInChildren<CharacterEntity>();
            actor.Setup(character, (CharacterDungeonAI.AIMode)0);
            actor.animation.dgn = null;
            var animator = actor.animation.animator;
            animator.cullingMode = AnimatorCullingMode.AlwaysAnimate;
            animator.applyRootMotion = false;
            animator.updateMode = AnimatorUpdateMode.UnscaledTime;
            animator.Play("Idle", 0, 0.2f);
            await character.appearance.ApplyAppearance(actor.transform, actor, false, true, false);
            FillFaceDefaults(character.appearance);
            actor.animation.SetFace("Normal");
            if (model != null) { model.SetActive(false); Destroy(model); }
            replacement.transform.position = StudioPosition;
            model = replacement;
            entity = actor;
            posed = expression = null;
            if (rig != null)
            {
                var target = model.transform.Find("Model/base10/Armature/root");
                rig.targets.Clear();
                rig.targets.Add(target == null ? model.transform : target);
                rig.Snap();
            }
        }
        catch
        {
            Destroy(replacement);
            throw;
        }
    }

    private static void FillFaceDefaults(CharacterData.CharacterAppearance appearance)
    {
        var database = Database.instance;
        if (appearance.faceItemBase == null) appearance.faceItemBase = database.GetFaceItem("Base_Regular");
        if (appearance.faceItemBrow == null) appearance.faceItemBrow = database.GetFaceItem("Brow_Regular");
        if (appearance.faceItemEye == null) appearance.faceItemEye = database.GetFaceItem("Eye_Regular");
        if (appearance.faceItemMouth == null) appearance.faceItemMouth = database.GetFaceItem("Mouth_Regular");
        if (appearance.faceItemPupils == null) appearance.faceItemPupils = database.GetFaceItem("Pupils_Regular");
    }

    private void LateUpdate()
    {
        if (entity == null || camera == null) return;
        model.transform.rotation = Quaternion.Euler(0, view.yaw, 0);
        var animation = entity.animation;
        if (posed != view.pose)
        {
            var animator = animation.animator;
            int state = Animator.StringToHash(view.pose);
            int fullState = Animator.StringToHash(animator.GetLayerName(0) + "." + view.pose);
            bool supported = animator.HasState(0, state) || animator.HasState(0, fullState);
            animator.speed = 1f;
            if (supported)
            {
                animator.Play(animator.HasState(0, state) ? state : fullState, 0, 0.3f);
                animator.Update(0f);
                if (view.pose != "Idle") animator.speed = 0f;
            }
            else animator.Play("Idle", 0, 0.2f);
            posed = view.pose;
        }
        if (expression != view.face)
        {
            animation.SetFace(view.face);
            expression = view.face;
        }
        var head = entity.animation.headBone;
        float height = head == null ? 1.65f : Mathf.Clamp(head.position.y - StudioPosition.y, 0.9f, 2.8f);
        float center = view.full ? 1.27f : height - 0.055f;
        float size = view.full ? 1.55f : height * 0.29f;
        Vector3 focus = StudioPosition + Vector3.up * center;
        camera.orthographicSize = size / Mathf.Clamp(view.zoom, 0.55f, 2.5f);
        camera.transform.position = focus + Vector3.forward * 4f;
        camera.transform.LookAt(focus);
    }

    private void Capture(ScriptableRenderContext context, Camera rendered)
    {
        if (rendered != camera || entity == null || pendingFrame || Time.realtimeSinceStartup < nextFrame) return;
        nextFrame = Time.realtimeSinceStartup + 0.033f;
        int renderedRevision = revision;
        if (synchronousCapture)
        {
            if (readbackTexture == null) readbackTexture = new Texture2D(Width, Height, TextureFormat.RGBA32, false);
            RenderTexture previous = RenderTexture.active;
            try
            {
                RenderTexture.active = output;
                readbackTexture.ReadPixels(new Rect(0, 0, Width, Height), 0, 0, false);
                readbackTexture.GetRawTextureData<byte>().CopyTo(pixels);
                PublishFrame(renderedRevision);
            }
            finally { RenderTexture.active = previous; }
            return;
        }
        pendingFrame = true;
        AsyncGPUReadback.Request(output, 0, TextureFormat.RGBA32, request =>
        {
            pendingFrame = false;
            if (frameView == null) return;
            if (request.hasError) { synchronousCapture = true; return; }
            request.GetData<byte>().CopyTo(pixels);
            PublishFrame(renderedRevision);
        });
    }

    private void PublishFrame(int renderedRevision)
    {
        frameView.Write(0, ++sequence);
        Thread.MemoryBarrier();
        frameView.Write(4, Width);
        frameView.Write(8, Height);
        frameView.Write(12, renderedRevision);
        frameView.WriteArray(Header, pixels, 0, FrameSize);
        Thread.MemoryBarrier();
        frameView.Write(0, ++sequence);
    }

    private void OnDestroy()
    {
        RenderPipelineManager.endCameraRendering -= Capture;
        if (frameView != null) { frameView.Dispose(); frameView = null; }
        if (frameMap != null) frameMap.Dispose();
        if (output != null) { output.Release(); Destroy(output); }
        if (readbackTexture != null) Destroy(readbackTexture);
        if (volume != null) volume.Destroy();
    }

    private static void EnsureStatuses(CharacterData character)
    {
        if (DungeonManager.GetStatusEffect("Female") == null || DungeonManager.GetStatusEffect("Human") == null)
        {
            var lookup = new Dictionary<string, DungeonStatusEffect>(StringComparer.Ordinal);
            foreach (TextAsset asset in Resources.LoadAll<TextAsset>("StatusEffects"))
            {
                var effect = JsonUtility.FromJson<DungeonStatusEffect>(asset.text);
                if (effect != null && !String.IsNullOrEmpty(effect.name)) lookup[effect.name] = effect;
            }
            var field = typeof(DungeonManager).GetField("statusEffectLookup", BindingFlags.Static | BindingFlags.NonPublic | BindingFlags.Public);
            field.SetValue(null, lookup);
        }
        character.statusEffects = Array.FindAll(character.statusEffects, value => DungeonManager.GetStatusEffect(value) != null);
        if (character.GetGeneOfType("Body") == null) throw new InvalidOperationException("Unity did not load the body genes.");
    }

    private sealed class Look
    {
        public CharacterData character;
        public int revision;
    }

    private sealed class View
    {
        public float yaw;
        public float zoom = 1;
        public bool full = true;
        public string pose = "Idle";
        public string face = "Normal";
    }
}
