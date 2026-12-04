using System;
using System.IO;
using System.Xml.Serialization;
using VRage.FileSystem;
using VRage.Utils;

namespace ClientPlugin.Settings;

public static class ConfigStorage
{
    private static readonly string ConfigFileName = string.Concat(Plugin.Name, ".cfg");
    private static string ConfigFilePath =>
        Path.Combine(MyFileSystem.UserDataPath, "Storage", ConfigFileName);

    public static void Save(Config config)
    {
        var path = ConfigFilePath;
        Directory.CreateDirectory(Path.GetDirectoryName(path));
        using (var text = File.CreateText(path))
            new XmlSerializer(typeof(Config)).Serialize(text, config);
    }

    // Without a version a new config would be upgraded on the next load as well
    public static Config Load()
    {
        var config = Read() ?? Config.Default;
        config.Upgrade();
        return config;
    }

    private static Config Read()
    {
        var path = ConfigFilePath;
        if (!File.Exists(path))
            return null;

        try
        {
            using (var streamReader = File.OpenText(path))
                return (Config)new XmlSerializer(typeof(Config)).Deserialize(streamReader);
        }
        catch (Exception)
        {
            MyLog.Default.Warning(
                $"{ConfigFileName}: Failed to read config file: {ConfigFilePath}"
            );
        }

        return null;
    }
}
