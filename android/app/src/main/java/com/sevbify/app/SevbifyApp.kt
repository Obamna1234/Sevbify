package com.sevbify.app

import android.app.Application
import com.sevbify.app.ui.Nav
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.launch

/** Starts the shared Python core once, loads your library, and connects the player. */
class SevbifyApp : Application(), coil.ImageLoaderFactory {
    /** Every picture the app loads goes through a connection check (NetGuard): a cover's link from a feed or an
     *  imported file can't make the phone contact a device on your own network. */
    override fun newImageLoader(): coil.ImageLoader =
        coil.ImageLoader.Builder(this).okHttpClient { NetGuard.client() }.build()

    val scope = CoroutineScope(SupervisorJob() + Dispatchers.Main)

    override fun onCreate() {
        super.onCreate()
        instance = this
        recordCrashes()
        I18n.load(this)
        Connection.start(this)               // knows when the phone loses or regains the internet
        Library.load(this)
        MusicServers.load(this)
        Session.start(this)
        Player.connect(this)                 // your own songs play even if the online core can't start
        scope.launch {
            // Starting Python takes a few seconds the first time (it unpacks itself): done in the background
            // inside Bridge.setup, so the app never freezes ("isn't responding") on its first start.
            try { Bridge.setup(this@SevbifyApp) } catch (e: Exception) { Nav.say("Online features couldn't start: ${e.message}") }
            // Load yt-dlp and the song finder now, so the first song you play isn't slowed down by it.
            try { Bridge.call("warm") } catch (e: Exception) { if (e is kotlinx.coroutines.CancellationException) throw e }
            autoUpdateYtdlp()
            try { Updater.check() } catch (_: Exception) { /* offline: try again tomorrow */ }
        }
    }

    /** If the app ever crashes, write what went wrong (the error and where in Sevbify's code, nothing about you) to
     *  crash.txt next to the debug log, so "Save debug log" includes it after you reopen the app. */
    private fun recordCrashes() {
        val previous = Thread.getDefaultUncaughtExceptionHandler()
        Thread.setDefaultUncaughtExceptionHandler { thread, error ->
            try {
                val dir = filesDir.resolve("core").also { it.mkdirs() }
                val text = "${java.time.Instant.now()}  Sevbify ${packageManager.getPackageInfo(packageName, 0).versionName} " +
                    "on Android ${android.os.Build.VERSION.RELEASE} (${android.os.Build.MANUFACTURER} ${android.os.Build.MODEL}), " +
                    "thread ${thread.name}\n${android.util.Log.getStackTraceString(error).take(20_000)}\n"
                java.io.File(dir, "crash.txt").let { f ->
                    val old = if (f.exists()) f.readText().takeLast(40_000) else ""
                    f.writeText(old + text)
                }
            } catch (_: Throwable) { }
            previous?.uncaughtException(thread, error)
        }
    }

    /** Once a week, when online: the newest official yt-dlp (YouTube changes often), checked against its checksum. */
    private suspend fun autoUpdateYtdlp() {
        val s = Library.settings
        if (!s.online || !s.autoUpdateYtdlp || System.currentTimeMillis() - s.lastYtdlpCheck < 7L * 24 * 3600 * 1000) return
        try {
            val info = Bridge.obj("ytdlp_info")
            s.lastYtdlpCheck = System.currentTimeMillis(); Library.changed()
            if (info.optInt("age_days", 0) < 7) return
            val res = Bridge.obj("update_ytdlp")
            if (res.optBoolean("changed")) Nav.say("yt-dlp was updated; it's used the next time Sevbify starts")
        } catch (_: Exception) { /* offline or GitHub unreachable: try again next week */ }
    }

    companion object {
        lateinit var instance: SevbifyApp
            private set
        /** A test build (debuggable): only then are problems written to Android's log. */
        val debuggable: Boolean get() = (instance.applicationInfo.flags and android.content.pm.ApplicationInfo.FLAG_DEBUGGABLE) != 0
    }
}
