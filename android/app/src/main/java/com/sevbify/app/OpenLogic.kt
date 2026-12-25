package com.sevbify.app

/** Which files another app may hand Sevbify to play ("Open with", "Share"). Pure rules, tested without a phone. */
object OpenLogic {
    /**
     * Only two kinds are let in; everything else (no scheme, http, anything unknown) is refused.
     *  - content: links of ANOTHER app. Sevbify's own providers are refused, however the name is written
     *    ("0@com.sevbify.app.updates" is still Sevbify's: Android drops the "0@"; "10@media" is another profile's files).
     *  - file: links whose real path is in shared storage and not in an app's private folder there
     *    (shared storage ignores capitals, so "android/DATA" is the same folder).
     * [realPath] is the canonical path of a file: link (null if it couldn't be worked out).
     */
    fun mayOpen(scheme: String?, authority: String?, realPath: String?, packageName: String, sharedRoots: List<String>): Boolean {
        when (scheme) {
            "content" -> {
                val a = (authority ?: "").lowercase()
                if ('%' in a) return false
                // Android writes another profile's provider as "10@media" (work profile, Secure Folder): judge the
                // name after the "@", so those open and "0@<Sevbify's own>" does not.
                val host = a.substringAfterLast('@')
                return host.isNotEmpty() && !host.startsWith(packageName.lowercase())
            }
            "file" -> {
                val p = (realPath ?: return false).lowercase()
                if (p.isEmpty() || "/../" in p || p.endsWith("/..")) return false
                if (p.startsWith("/data/") || "/${packageName.lowercase()}/" in "$p/") return false   // never an app's own folder, wherever it is
                val inShared = sharedRoots.any { r -> val root = r.lowercase().trimEnd('/'); root.isNotEmpty() && (p.startsWith("$root/")) }
                return inShared && "/android/data/" !in p && "/android/obb/" !in p
            }
            else -> return false
        }
    }
}
