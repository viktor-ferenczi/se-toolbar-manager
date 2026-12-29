using System.Reflection;
using ClientPlugin.Logic;
using ClientPlugin.Patches;
using ClientPlugin.Settings;
using ClientPlugin.Settings.Layouts;
using HarmonyLib;
using Sandbox.Game.World;
using Sandbox.Graphics.GUI;
using VRage.Plugins;

// Define assembly version when compiled by Pulsar
#if !LOCAL_BUILD
[assembly: AssemblyVersion("1.11.0.0")]
[assembly: AssemblyFileVersion("1.11.0.0")]

#endif

namespace ClientPlugin;

// ReSharper disable once UnusedType.Global
public class Plugin : IPlugin
{
    public const string Name = "ToolbarManager";
    public static Plugin Instance { get; private set; }
    private SettingsGenerator settingsGenerator;

    [System.Runtime.CompilerServices.MethodImpl(
        System.Runtime.CompilerServices.MethodImplOptions.NoInlining
    )]
    public void Init(object gameInstance)
    {
        Instance = this;
        Instance.settingsGenerator = new SettingsGenerator();

        var harmony = new Harmony(Name);
        harmony.PatchAll(Assembly.GetExecutingAssembly());

        MySession.OnLoading += OnSessionLoading;
        MySession.OnUnloading += CharacterToolbarGroups.Reset;
    }

    public void Dispose()
    {
        // IMPORTANT: Do NOT call harmony.UnpatchAll() here! It may break other plugins.

        MySession.OnLoading -= OnSessionLoading;
        MySession.OnUnloading -= CharacterToolbarGroups.Reset;

        Instance = null;
    }

    public void Update() => CharacterToolbarGroups.Tick();

    private void OnSessionLoading()
    {
        MyGuiScreenToolbarConfigBasePatch.OnSessionLoading();
        ItemGroupToolbarItem.OnSessionLoading();
        FittingBlock.OnSessionLoading();
        BlockVariants.OnSessionLoading();
        VanillaGroupSlotPatch.OnSessionLoading();

        // Another world may load other mods, so the definitions behind the group items change
        foreach (var group in Config.Current.ItemGroups)
            group.Items = group.Items;
    }

    // ReSharper disable once UnusedMember.Global
    public void OpenConfigDialog()
    {
        Instance.settingsGenerator.SetLayout<Simple>();
        MyGuiSandbox.AddScreen(Instance.settingsGenerator.Dialog);
    }
}
