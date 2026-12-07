package lan.phonetext.transfer;

import java.util.regex.Matcher;
import java.util.regex.Pattern;

final class PairingAddress {
    private static final String PREFIX = "PHONETEXT1:";
    private static final Pattern FORMAT = Pattern.compile(
            "http://((?:[0-9]{1,3}\\.){3}[0-9]{1,3}):([1-9][0-9]{0,4})(/s/[A-Za-z0-9_-]{22})");

    private PairingAddress() { }

    static String parse(String value) {
        if (value == null) return null;
        String address = value.trim();
        if (address.startsWith(PREFIX)) address = address.substring(PREFIX.length());

        Matcher match = FORMAT.matcher(address);
        if (!match.matches() || Integer.parseInt(match.group(2)) > 65535) return null;

        String[] octets = match.group(1).split("\\.");
        for (String octet : octets) {
            if (Integer.parseInt(octet) > 255 || (octet.length() > 1 && octet.charAt(0) == '0')) return null;
        }
        int second = Integer.parseInt(octets[1]);
        boolean local = octets[0].equals("10") ||
                (octets[0].equals("172") && second >= 16 && second <= 31) ||
                (octets[0].equals("192") && second == 168);
        return local ? address : null;
    }
}
