using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Xml.Linq;

namespace ClientPlugin.Logic;

// Remembers which group sits in which character-toolbar slot, so the client can put the groups
// back after the server hands over a toolbar that has them dropped (a vanilla server keeps no
// group item on a character toolbar). See Docs/groups.md.
//
// The placement is kept per world and per character identity, in the plugin's own data folder,
// one file per world named by the world's GUID. The GUID stays the same when a server changes
// its address and is shared by every region of one world, so a player's groups follow them
// between Octahedron EU and US; a different world (a new save) gets its own file.
//
// This class has no game dependency on purpose, so tests/ToolbarGroupStore.Tests runs it offline.
// It logs through a caller-supplied action rather than a game logger, for the same reason.
public class ToolbarGroupStore
{
    private readonly string dir;
    private readonly Action<string> log;

    // One world's placement, loaded on first use: identity -> slot -> group id.
    private readonly Dictionary<Guid, Dictionary<long, Dictionary<int, string>>> worlds = new();

    // Worlds whose file could not be read and could not be set aside: saving is held off for the
    // session so a damaged or locked file is never silently overwritten.
    private readonly HashSet<Guid> blocked = new();

    public ToolbarGroupStore(string dir, Action<string> log = null)
    {
        this.dir = dir;
        this.log = log ?? (_ => { });
    }

    // Whether the re-apply may put a group into a slot: only an empty slot or one that still holds
    // one of our own group items. A slot the player filled with something else, or cleared, is left
    // as it is.
    public static bool ShouldFill(bool slotEmpty, bool slotHoldsOurGroup) =>
        slotEmpty || slotHoldsOurGroup;

    // The groups to put back for one character, slot -> group id. Empty when there is nothing or the
    // file is missing or damaged.
    public IReadOnlyDictionary<int, string> Placement(Guid world, long identity)
    {
        var byIdentity = World(world);
        return byIdentity.TryGetValue(identity, out var slots)
            ? slots
            : new Dictionary<int, string>();
    }

    // Records that a group now sits in a slot, and saves.
    public void Set(Guid world, long identity, int slot, string groupId)
    {
        var slots = Slots(world, identity);
        if (slots.TryGetValue(slot, out var current) && current == groupId)
            return;
        slots[slot] = groupId;
        Save(world);
    }

    // Forgets a slot (the player cleared it or put something else there), and saves. A slot the
    // player clears stays cleared: it is not put back on the next join.
    public void Remove(Guid world, long identity, int slot)
    {
        var byIdentity = World(world);
        if (!byIdentity.TryGetValue(identity, out var slots) || !slots.Remove(slot))
            return;
        if (slots.Count == 0)
            byIdentity.Remove(identity);
        Save(world);
    }

    private Dictionary<long, Dictionary<int, string>> World(Guid world)
    {
        if (!worlds.TryGetValue(world, out var byIdentity))
            worlds[world] = byIdentity = Read(world);
        return byIdentity;
    }

    private Dictionary<int, string> Slots(Guid world, long identity)
    {
        var byIdentity = World(world);
        if (!byIdentity.TryGetValue(identity, out var slots))
            byIdentity[identity] = slots = new Dictionary<int, string>();
        return slots;
    }

    private string PathFor(Guid world) => Path.Combine(dir, world.ToString("N") + ".xml");

    // A missing file is simply no placement. A damaged or locked file is set aside as <name>.bad so
    // the next save does not overwrite it; if it cannot even be set aside, saving is held off for the
    // session. Either way reading never throws and never breaks the toolbar.
    private Dictionary<long, Dictionary<int, string>> Read(Guid world)
    {
        var result = new Dictionary<long, Dictionary<int, string>>();
        var path = PathFor(world);
        if (!File.Exists(path))
            return result;

        try
        {
            var document = XDocument.Load(path);
            foreach (
                var character in document.Root?.Elements("Character") ?? Array.Empty<XElement>()
            )
            {
                if (
                    !long.TryParse(
                        (string)character.Attribute("identity"),
                        NumberStyles.Integer,
                        CultureInfo.InvariantCulture,
                        out var identity
                    )
                )
                    continue;

                var slots = new Dictionary<int, string>();
                foreach (var slot in character.Elements("Slot"))
                {
                    var groupId = (string)slot.Attribute("group");
                    if (
                        groupId != null
                        && int.TryParse(
                            (string)slot.Attribute("index"),
                            NumberStyles.Integer,
                            CultureInfo.InvariantCulture,
                            out var index
                        )
                    )
                        slots[index] = groupId;
                }

                if (slots.Count != 0)
                    result[identity] = slots;
            }

            return result;
        }
        catch (Exception readError)
        {
            var bad = path + ".bad";
            try
            {
                // File.Move has no overwrite overload on .NET Framework 4.8 (Pulsar Legacy builds this for
                // net48), so clear any earlier .bad first.
                File.Delete(bad);
                File.Move(path, bad);
                log(
                    $"ToolbarManager: toolbar-group record {path} was unreadable ({readError.Message}); set it aside as {bad}"
                );
            }
            catch (Exception moveError)
            {
                blocked.Add(world);
                log(
                    $"ToolbarManager: toolbar-group record {path} was unreadable ({readError.Message}) and could not be set aside ({moveError.Message}); not saving groups for this world this session"
                );
            }

            return new Dictionary<long, Dictionary<int, string>>();
        }
    }

    // Writes to a temporary file first and moves it into place, so a crash while writing leaves the
    // old file, not a half-written one. A failed save is logged, never swallowed.
    private void Save(Guid world)
    {
        var path = PathFor(world);
        if (blocked.Contains(world))
        {
            log(
                $"ToolbarManager: not saving toolbar-group record {path} (an unreadable file is held)"
            );
            return;
        }

        var byIdentity = worlds[world];
        if (byIdentity.Count == 0)
        {
            try
            {
                File.Delete(path);
            }
            catch (Exception error)
            {
                log(
                    $"ToolbarManager: could not remove empty toolbar-group record {path}: {error.Message}"
                );
            }
            return;
        }

        var root = new XElement("World");
        foreach (var pair in byIdentity)
        {
            var character = new XElement(
                "Character",
                new XAttribute("identity", pair.Key.ToString(CultureInfo.InvariantCulture))
            );
            foreach (var slot in pair.Value)
                character.Add(
                    new XElement(
                        "Slot",
                        new XAttribute("index", slot.Key.ToString(CultureInfo.InvariantCulture)),
                        new XAttribute("group", slot.Value)
                    )
                );
            root.Add(character);
        }

        try
        {
            Directory.CreateDirectory(dir);
            var temporary = path + ".tmp";
            new XDocument(root).Save(temporary);
            if (File.Exists(path))
                File.Replace(temporary, path, null);
            else
                File.Move(temporary, path);
        }
        catch (Exception error)
        {
            log($"ToolbarManager: could not save toolbar-group record {path}: {error.Message}");
        }
    }
}
