param([string]$Library, [string]$Procedure)
$ErrorActionPreference = 'Stop'
if ([Environment]::Is64BitProcess -or $Library -notmatch '^(api|ext)-ms-[a-z0-9-]+\.dll$') { throw 'Expected a WOW64 API set' }
Add-Type -TypeDefinition @'
using System;
using System.Runtime.InteropServices;
public static class SystemContracts {
  [DllImport("kernel32", CharSet=CharSet.Unicode)]
  public static extern IntPtr LoadLibraryEx(string name, IntPtr file, uint flags);
  [DllImport("kernel32", ExactSpelling=true, CharSet=CharSet.Ansi)]
  public static extern IntPtr GetProcAddress(IntPtr lib, string name);
}
'@
$module = [SystemContracts]::LoadLibraryEx($Library,[IntPtr]::Zero,0x800)
if ($module -eq [IntPtr]::Zero -or [SystemContracts]::GetProcAddress($module,$Procedure) -eq [IntPtr]::Zero) {
  throw "Unresolved Windows API contract $Library / $Procedure"
}
