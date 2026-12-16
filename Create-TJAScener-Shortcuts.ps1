$ErrorActionPreference = 'Stop'

$root = $PSScriptRoot
$appId = 'Reg0lino.TJAScener'
$pythonw = Join-Path $root '.venv\Scripts\pythonw.exe'
$icon = Join-Path $root 'tjascener.ico'
$appScript = Join-Path $root 'app.py'

foreach ($required in @($pythonw, $icon, $appScript)) {
    if (-not (Test-Path -LiteralPath $required -PathType Leaf)) {
        throw "Required TJAScener file not found: $required"
    }
}

# Use the native Shell Link interfaces so the AppUserModelID is stored inside
# each .lnk file, not merely in a PowerShell/WScript object.
$source = @'
using System;
using System.Runtime.InteropServices;
using System.Runtime.InteropServices.ComTypes;

namespace TjaShortcutIdentity {
    [ComImport, Guid("00021401-0000-0000-C000-000000000046")]
    public class ShellLinkClass { }

    [ComImport, InterfaceType(ComInterfaceType.InterfaceIsIUnknown),
     Guid("000214F9-0000-0000-C000-000000000046")]
    public interface IShellLinkW {
        void GetPath(IntPtr file, int cch, IntPtr data, int flags);
        void GetIDList(out IntPtr itemIdList);
        void SetIDList(IntPtr itemIdList);
        void GetDescription(IntPtr name, int cch);
        void SetDescription([MarshalAs(UnmanagedType.LPWStr)] string name);
        void GetWorkingDirectory(IntPtr directory, int cch);
        void SetWorkingDirectory([MarshalAs(UnmanagedType.LPWStr)] string directory);
        void GetArguments(IntPtr arguments, int cch);
        void SetArguments([MarshalAs(UnmanagedType.LPWStr)] string arguments);
        void GetHotkey(out short hotkey);
        void SetHotkey(short hotkey);
        void GetShowCmd(out int showCommand);
        void SetShowCmd(int showCommand);
        void GetIconLocation(IntPtr iconPath, int cch, out int iconIndex);
        void SetIconLocation([MarshalAs(UnmanagedType.LPWStr)] string iconPath, int iconIndex);
        void SetRelativePath([MarshalAs(UnmanagedType.LPWStr)] string path, int reserved);
        void Resolve(IntPtr owner, int flags);
        void SetPath([MarshalAs(UnmanagedType.LPWStr)] string path);
    }

    [ComImport, InterfaceType(ComInterfaceType.InterfaceIsIUnknown),
     Guid("886D8EEB-8CF2-4446-8D02-CDBA1DBDCF99")]
    public interface IPropertyStore {
        void GetCount(out uint count);
        void GetAt(uint index, out PROPERTYKEY key);
        void GetValue(ref PROPERTYKEY key, out PROPVARIANT value);
        void SetValue(ref PROPERTYKEY key, ref PROPVARIANT value);
        void Commit();
    }

    [ComImport, InterfaceType(ComInterfaceType.InterfaceIsIUnknown),
     Guid("0000010b-0000-0000-C000-000000000046")]
    public interface IPersistFile {
        void GetClassID(out Guid classId);
        [PreserveSig] int IsDirty();
        void Load([MarshalAs(UnmanagedType.LPWStr)] string fileName, int mode);
        void Save([MarshalAs(UnmanagedType.LPWStr)] string fileName, bool remember);
        void SaveCompleted([MarshalAs(UnmanagedType.LPWStr)] string fileName);
        void GetCurFile([MarshalAs(UnmanagedType.LPWStr)] out string fileName);
    }

    [StructLayout(LayoutKind.Sequential)]
    public struct PROPERTYKEY {
        public Guid fmtid;
        public uint pid;
    }

    // PROPVARIANT is 24 bytes on 64-bit Windows. The explicit size matters:
    // undersizing this structure can corrupt the COM call stack/data.
    [StructLayout(LayoutKind.Explicit, Size = 24)]
    public struct PROPVARIANT {
        [FieldOffset(0)] public ushort vt;
        [FieldOffset(8)] public IntPtr pointerValue;
    }

    public static class ShortcutBuilder {
        [DllImport("ole32.dll")]
        private static extern int PropVariantClear(ref PROPVARIANT value);

        public static void Create(
            string temporaryPath,
            string targetPath,
            string arguments,
            string workingDirectory,
            string iconPath,
            string appUserModelId
        ) {
            object shellLinkObject = new ShellLinkClass();
            IShellLinkW shellLink = (IShellLinkW)shellLinkObject;
            IPropertyStore propertyStore = (IPropertyStore)shellLinkObject;

            try {
                shellLink.SetPath(targetPath);
                shellLink.SetArguments(arguments);
                shellLink.SetWorkingDirectory(workingDirectory);
                shellLink.SetIconLocation(iconPath, 0);
                shellLink.SetDescription("TJAScener");
                shellLink.SetShowCmd(1);

                PROPERTYKEY appIdKey = new PROPERTYKEY {
                    fmtid = new Guid("9F4C2855-9F79-4B39-A8D0-E1D42DE1D5F3"),
                    pid = 5
                };

                PROPVARIANT appIdValue = new PROPVARIANT {
                    vt = 31, // VT_LPWSTR
                    pointerValue = Marshal.StringToCoTaskMemUni(appUserModelId)
                };

                try {
                    propertyStore.SetValue(ref appIdKey, ref appIdValue);
                    propertyStore.Commit();
                }
                finally {
                    PropVariantClear(ref appIdValue);
                }

                ((IPersistFile)shellLinkObject).Save(temporaryPath, true);
            }
            finally {
                // The interface casts share one RCW; release the COM object once.
                if (Marshal.IsComObject(shellLinkObject))
                    Marshal.ReleaseComObject(shellLinkObject);
            }
        }
    }
}
'@

if (-not ('TjaShortcutIdentity.ShortcutBuilder' -as [type])) {
    Add-Type -TypeDefinition $source -Language CSharp
}

$desktop = [Environment]::GetFolderPath('Desktop')
$startMenu = Join-Path $env:APPDATA 'Microsoft\Windows\Start Menu\Programs'
New-Item -ItemType Directory -Path $startMenu -Force | Out-Null

$shortcutPaths = @(
    (Join-Path $desktop 'TJAScener.lnk'),
    (Join-Path $startMenu 'TJAScener.lnk')
)

foreach ($shortcutPath in $shortcutPaths) {
    $directory = Split-Path -Parent $shortcutPath
    $temporaryPath = Join-Path $directory ('.TJAScener-' + [guid]::NewGuid().ToString('N') + '.lnk')

    try {
        [TjaShortcutIdentity.ShortcutBuilder]::Create(
            $temporaryPath,
            $pythonw,
            ('"' + $appScript + '"'),
            $root,
            $icon,
            $appId
        )

        if (-not (Test-Path -LiteralPath $temporaryPath -PathType Leaf)) {
            throw "Windows did not create the temporary shortcut: $temporaryPath"
        }

        # Replace only after the new shortcut has been completely written.
        Move-Item -LiteralPath $temporaryPath -Destination $shortcutPath -Force
        Write-Host "Created $shortcutPath" -ForegroundColor Green
    }
    catch {
        if (Test-Path -LiteralPath $temporaryPath) {
            Remove-Item -LiteralPath $temporaryPath -Force -ErrorAction SilentlyContinue
        }
        throw
    }
}

Write-Host ''
Write-Host 'TJAScener shortcuts created.' -ForegroundColor Green
Write-Host 'Unpin the old Python taskbar icon, then open TJAScener from the Start Menu and pin that entry.' -ForegroundColor Yellow
