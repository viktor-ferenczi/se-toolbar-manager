using System;
using System.Diagnostics.CodeAnalysis;
using ClientPlugin;
using ClientPlugin.Logic;
using HarmonyLib;
using Sandbox.Game.Entities.Character;
using Sandbox.Game.Multiplayer;
using Sandbox.Game.Screens.Helpers;
using Sandbox.Game.World;
using VRage.FileSystem;
using VRage.Utils;

namespace ClientPlugin.Patches;

// Puts the player's group items back into their character-toolbar slots after the server hands over a toolbar
// that has them dropped. Only on a dedicated server: in single player and on a hosted game the world save keeps
// the groups, so the plugin does nothing there (Sync.IsServer). See Docs/groups.md.
//
// Every event that loads or replaces the character toolbar (a world load, a control change on a join, a respawn
// or a handover) only raises a pending flag. The per-frame tick does the one re-apply, once the world id, the
// local identity and the character toolbar all exist; it writes to the character's own toolbar, never to the
// current one (which is the cockpit's while seated). This way a join that spawns the player seated, where the
// character never becomes the controlled entity, still gets its groups back.
public static class CharacterToolbarGroups
{
    private static ToolbarGroupStore store;

    public static ToolbarGroupStore Store =>
        store ??= new ToolbarGroupStore(
            System.IO.Path.Combine(
                MyFileSystem.UserDataPath,
                "ToolbarManager",
                "CharacterToolbarGroups"
            ),
            MyLog.Default.WriteLine
        );

    // The world's own GUID, the key the placement is kept under. Empty before a world is loaded.
    private static Guid World => MySession.Static?.WorldId ?? Guid.Empty;

    // While we put the groups back, so the toolbar change it causes is not recorded again.
    public static bool Reapplying { get; private set; }

    // While the game reloads the whole character toolbar from an object builder: the slots it empties are the
    // server dropping our groups, not the player clearing them, so they must not be recorded.
    public static bool Loading { get; private set; }

    // A toolbar load or a control change raised this; the tick re-applies and clears it. While it is up the
    // toolbar is settling from the server, so slot changes are not recorded as the player's either.
    public static bool Pending { get; private set; }

    // A character-toolbar edit is recorded only on a client of a dedicated server, once a world and a local
    // identity are known, and only when the toolbar is not being loaded, re-applied or still settling.
    public static bool Track =>
        !Reapplying
        && !Loading
        && !Pending
        && !Sync.IsServer
        && World != Guid.Empty
        && MySession.Static?.LocalHumanPlayer != null;

    public static void Record(int slot, string groupId)
    {
        var identity = MySession.Static?.LocalHumanPlayer?.Identity?.IdentityId;
        if (Track && identity.HasValue)
            Store.Set(World, identity.Value, slot, groupId);
    }

    public static void Forget(int slot)
    {
        var identity = MySession.Static?.LocalHumanPlayer?.Identity?.IdentityId;
        if (Track && identity.HasValue)
            Store.Remove(World, identity.Value, slot);
    }

    // The one place the re-apply runs. Called from the plugin's per-frame Update: cheap when nothing is pending.
    public static void Tick()
    {
        if (!Pending)
            return;

        // Single player and hosted games keep the groups in the world save; only a dedicated server drops them.
        if (Sync.IsServer)
        {
            Pending = false;
            return;
        }

        var toolbar = MyToolbarComponent.CharacterToolbar;
        var world = World;
        var identity = MySession.Static?.LocalHumanPlayer?.Identity?.IdentityId;
        if (toolbar == null || world == Guid.Empty || !identity.HasValue)
            return; // not ready yet: stay pending and try on a later tick

        Reapplying = true;
        try
        {
            foreach (var placed in Store.Placement(world, identity.Value))
            {
                // One bad slot must not take down the game through Plugin.Update: log it and go on.
                try
                {
                    var slot = placed.Key;
                    if (slot < 0 || slot >= toolbar.ItemCount)
                        continue;

                    // A group the player has since deleted would come back as "Missing group"; skip it, but keep
                    // the record so it returns if the group is recreated or synced from another PC.
                    if (Config.Current.FindItemGroup(placed.Value) == null)
                        continue;

                    var current = toolbar.GetItemAtIndex(slot);
                    if (
                        ToolbarGroupStore.ShouldFill(
                            current == null,
                            current is ItemGroupToolbarItem
                        )
                    )
                        toolbar.SetItemAtIndex(slot, new ItemGroupToolbarItem(placed.Value));
                }
                catch (Exception error)
                {
                    MyLog.Default.WriteLine(
                        $"ToolbarManager: could not re-apply a toolbar group in slot {placed.Key}: {error.Message}"
                    );
                }
            }
        }
        finally
        {
            Reapplying = false;
            Pending = false;
        }
    }

    // Leaving the world clears all state, so nothing is applied in the next world.
    public static void Reset()
    {
        Pending = false;
        Loading = false;
        Reapplying = false;
    }

    // The character toolbar is being loaded from an object builder (a join loads the server's copy, a new
    // character loads the default). Guard the reload so its emptied slots are not recorded, and ask for a
    // re-apply once the identity is known. The flag is cleared in a finalizer so a throw cannot leave it stuck.
    [HarmonyPatch(typeof(MyToolbarComponent))]
    [SuppressMessage("ReSharper", "UnusedType.Global")]
    [SuppressMessage("ReSharper", "UnusedMember.Local")]
    public static class InitCharacterToolbarPatch
    {
        [HarmonyPrefix]
        [HarmonyPatch(nameof(MyToolbarComponent.InitCharacterToolbar))]
        private static void Prefix() => Loading = true;

        [HarmonyFinalizer]
        [HarmonyPatch(nameof(MyToolbarComponent.InitCharacterToolbar))]
        private static void Finalizer()
        {
            Pending = true;
            Loading = false;
        }
    }

    // The local character gained control (a join on foot, a respawn, or a handover between cluster nodes). The
    // server's toolbar has arrived, so ask for a re-apply.
    [HarmonyPatch(typeof(MyCharacter))]
    [SuppressMessage("ReSharper", "UnusedType.Global")]
    [SuppressMessage("ReSharper", "UnusedMember.Local")]
    [SuppressMessage("ReSharper", "InconsistentNaming")]
    public static class OnControlAcquiredPatch
    {
        [HarmonyPostfix]
        [HarmonyPatch("OnControlAcquired")]
        private static void Postfix(MyCharacter __instance)
        {
            if (__instance == MySession.Static?.LocalCharacter)
                Pending = true;
        }
    }
}
