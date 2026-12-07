package com.ankicollector.app.v14;

import android.text.Html;

import org.json.JSONException;
import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.net.HttpURLConnection;
import java.net.URI;
import java.net.URL;
import java.net.URLEncoder;
import java.nio.charset.StandardCharsets;
import java.util.Locale;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

final class XPostSource {
    private static final Pattern POST_PATH = Pattern.compile(
            "/(?:([A-Za-z0-9_]{1,50})/status|i/web/status)/([0-9]{1,20})"
                    + "(?:/(?:photo|video)/[0-9]+)?/?", Pattern.CASE_INSENSITIVE);
    private static final Pattern POST_MARKUP = Pattern.compile(
            "<blockquote\\b[^>]*>(.*?)</blockquote\\s*>", Pattern.CASE_INSENSITIVE | Pattern.DOTALL);
    private static final Pattern PARAGRAPH = Pattern.compile(
            "<p\\b[^>]*>(.*?)</p\\s*>", Pattern.CASE_INSENSITIVE | Pattern.DOTALL);
    private static final int MAX_RESPONSE_BYTES = 256 * 1024;

    private XPostSource() {}

    static String canonicalUrl(String input) {
        if (input == null || input.length() > 4096) return null;
        String value = input.trim();
        if (value.regionMatches(true, 0, "www.", 0, 4)) value = "https://" + value;
        URI uri;
        try {
            uri = URI.create(value);
        } catch (IllegalArgumentException invalidUrl) {
            return null;
        }
        String host = uri.getHost();
        if (host == null || uri.getUserInfo() != null || uri.getPort() != -1
                || !("https".equalsIgnoreCase(uri.getScheme()) || "http".equalsIgnoreCase(uri.getScheme()))) {
            return null;
        }
        switch (host.toLowerCase(Locale.ROOT)) {
            case "x.com":
            case "www.x.com":
            case "mobile.x.com":
            case "twitter.com":
            case "www.twitter.com":
            case "mobile.twitter.com":
                break;
            default:
                return null;
        }
        Matcher path = POST_PATH.matcher(uri.getRawPath());
        if (!path.matches()) return null;
        String handle = path.group(1);
        String prefix = handle == null ? "i" : handle;
        return "https://x.com/" + prefix + "/status/" + path.group(2);
    }

    static String fetchText(String postUrl) throws IOException, JSONException {
        String query = URLEncoder.encode(postUrl, "UTF-8");
        URL endpoint = new URL("https://publish.x.com/oembed?url=" + query
                + "&omit_script=true&hide_thread=true&dnt=true");
        HttpURLConnection connection = (HttpURLConnection) endpoint.openConnection();
        connection.setInstanceFollowRedirects(false);
        connection.setUseCaches(false);
        connection.setConnectTimeout(6000);
        connection.setReadTimeout(6000);
        connection.setRequestProperty("Accept", "application/json");
        try {
            if (connection.getResponseCode() != HttpURLConnection.HTTP_OK) {
                throw new IOException("X did not return a public post");
            }
            try (InputStream response = connection.getInputStream()) {
                JSONObject result = new JSONObject(readResponse(response));
                String returnedUrl = canonicalUrl(result.optString("url"));
                if (returnedUrl == null || !postId(returnedUrl).equals(postId(postUrl))) {
                    throw new IOException("X returned a different post");
                }
                return extractText(result.optString("html"));
            }
        } finally {
            connection.disconnect();
        }
    }

    private static String postId(String url) {
        return url.substring(url.lastIndexOf('/') + 1);
    }

    private static String readResponse(InputStream response) throws IOException {
        ByteArrayOutputStream bytes = new ByteArrayOutputStream();
        byte[] buffer = new byte[4096];
        int count;
        while ((count = response.read(buffer)) != -1) {
            if (bytes.size() + count > MAX_RESPONSE_BYTES) throw new IOException("X response too large");
            bytes.write(buffer, 0, count);
        }
        return new String(bytes.toByteArray(), StandardCharsets.UTF_8);
    }

    private static String extractText(String html) throws IOException {
        Matcher post = POST_MARKUP.matcher(html);
        if (!post.find()) throw new IOException("No post returned by X");
        Matcher paragraphs = PARAGRAPH.matcher(post.group(1));
        StringBuilder body = new StringBuilder();
        while (paragraphs.find()) {
            String text = Html.fromHtml(paragraphs.group(1), Html.FROM_HTML_MODE_COMPACT).toString().trim();
            if (text.isEmpty()) continue;
            if (body.length() > 0) body.append('\n');
            body.append(text);
        }
        if (body.length() == 0) throw new IOException("X post has no readable text");
        return body.toString();
    }
}
