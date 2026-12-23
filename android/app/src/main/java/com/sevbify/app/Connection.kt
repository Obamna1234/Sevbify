package com.sevbify.app

import android.content.Context
import android.net.ConnectivityManager
import android.net.Network
import android.net.NetworkCapabilities
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue

/** Whether the phone can reach the internet right now, kept up to date while the app runs (Wi-Fi drops, plane mode,
 *  coming back online). Only asks Android about the connection: nothing is sent anywhere. Screens read [connected]
 *  and redraw when it changes. */
object Connection {
    var connected by mutableStateOf(true)
        private set
    private var manager: ConnectivityManager? = null
    private var current: Network? = null

    fun start(context: Context) {
        if (manager != null) return
        val m = context.getSystemService(ConnectivityManager::class.java) ?: return
        manager = m
        connected = reachable(m)
        try {
            m.registerDefaultNetworkCallback(object : ConnectivityManager.NetworkCallback() {
                override fun onAvailable(network: Network) { current = network }
                override fun onCapabilitiesChanged(network: Network, caps: NetworkCapabilities) { current = network; connected = ok(caps) }
                // Trust the "lost" signal itself: asking Android again right now can still name the dying network as active.
                // (Only if it is the one in use: switching from Wi-Fi to mobile data must not read as offline.)
                override fun onLost(network: Network) { if (network == current) { current = null; connected = false } }
            }, android.os.Handler(android.os.Looper.getMainLooper()))       // on the main thread, like every other reader of these
        } catch (_: Exception) { /* no live updates; "Try again" still re-checks */ }
    }

    /** Ask Android again now ("Try again"). */
    fun recheck() { manager?.let { connected = reachable(it) } }

    /** Conservative on purpose: any network that says it has internet counts as connected. Android's own "validated"
     *  check can lag a few seconds after a start or a reconnect, and wrongly hiding the web parts is worse than showing
     *  them (a search that can't reach the web already says so). A Wi-Fi that is connected but has no internet behind
     *  it is therefore not called offline here. */
    private fun ok(c: NetworkCapabilities) = c.hasCapability(NetworkCapabilities.NET_CAPABILITY_INTERNET)

    private fun reachable(m: ConnectivityManager): Boolean {
        val n = m.activeNetwork ?: return false
        val c = m.getNetworkCapabilities(n) ?: return false
        return ok(c)
    }
}
