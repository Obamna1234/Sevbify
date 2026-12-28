package com.sevbify.app

import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class NetGuardTest {
    private fun v4(s: String) = s.split(".").map { it.toInt().toByte() }.toByteArray()
    private fun v6(s: String) = java.net.InetAddress.getByName(s).let { a ->
        // Java turns ::ffff:a.b.c.d into a 4-byte address by itself; the rule must hold either way
        a.address
    }

    @Test fun homeAndSpecialIPv4AreNotPublic() {
        for (a in listOf("10.0.0.1", "10.255.255.255", "172.16.0.1", "172.31.255.254", "192.168.1.1", "192.168.178.1",
                         "127.0.0.1", "127.1.2.3", "0.0.0.0", "0.1.2.3", "169.254.169.254", "100.64.0.1", "100.127.255.255",
                         "192.0.0.8", "192.0.2.1", "198.18.0.1", "198.19.255.255", "198.51.100.7", "203.0.113.9",
                         "224.0.0.251", "239.255.255.250", "240.0.0.1", "255.255.255.255"))
            assertFalse(a, NetGuard.isPublic(v4(a)))
    }

    @Test fun ordinaryIPv4IsPublic() {
        for (a in listOf("8.8.8.8", "1.1.1.1", "93.184.216.34", "172.15.255.255", "172.32.0.1", "100.63.255.255",
                         "100.128.0.1", "192.167.1.1", "192.169.1.1", "198.17.0.1", "198.20.0.1", "223.255.255.254"))
            assertTrue(a, NetGuard.isPublic(v4(a)))
    }

    @Test fun homeAndSpecialIPv6AreNotPublic() {
        for (a in listOf("::", "::1", "fc00::1", "fd12:3456:789a::1", "fe80::1", "fec0::1", "ff02::1", "2001:db8::1",
                         "64:ff9b::c0a8:101",          // NAT64 with 192.168.1.1 inside
                         "2002:c0a8:101::1",           // 6to4 with 192.168.1.1 inside
                         "2002:a00:1::1", "::c0a8:101", "::ffff:0:c0a8:101", "1::1", "4000::1", "e000::1"))
            assertFalse(a, NetGuard.isPublic(v6(a)))
        // written out by hand (Java would shorten this one to 4 bytes): ::ffff:192.168.1.1
        val mapped = ByteArray(16).also { it[10] = 0xff.toByte(); it[11] = 0xff.toByte(); it[12] = 192.toByte(); it[13] = 168.toByte(); it[14] = 1; it[15] = 1 }
        assertFalse(NetGuard.isPublic(mapped))
    }

    @Test fun ordinaryIPv6IsPublic() {
        for (a in listOf("2606:4700:4700::1111", "2a00:1450:4001:80b::200e", "64:ff9b::808:808", "2002:808:808::1"))
            assertTrue(a, NetGuard.isPublic(v6(a)))
        val mapped = ByteArray(16).also { it[10] = 0xff.toByte(); it[11] = 0xff.toByte(); it[12] = 8; it[13] = 8; it[14] = 8; it[15] = 8 }
        assertTrue(NetGuard.isPublic(mapped))
    }

    @Test fun anythingThatIsNotAnAddressIsNotPublic() {
        assertFalse(NetGuard.isPublic(ByteArray(0))); assertFalse(NetGuard.isPublic(ByteArray(5))); assertFalse(NetGuard.isPublic(ByteArray(15)))
    }
}
