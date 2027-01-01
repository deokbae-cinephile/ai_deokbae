package io.github.deokbae

import java.net.HttpURLConnection
import java.net.URL

/** 맥의 덕배에게 묻는다. 맥이 꺼져 있으면 IOException */
object Server {
    fun get(path: String, wait: Int = 6000): String {
        val connection = URL(BuildConfig.URL + path).openConnection() as HttpURLConnection
        try {
            connection.connectTimeout = 4000
            connection.readTimeout = wait
            return connection.inputStream.bufferedReader().use { it.readText() }
        } finally {
            connection.disconnect()
        }
    }
}
