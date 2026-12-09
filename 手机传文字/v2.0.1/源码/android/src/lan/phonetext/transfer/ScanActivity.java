package lan.phonetext.transfer;

import android.app.Activity;
import android.content.Intent;
import android.graphics.Canvas;
import android.graphics.Color;
import android.graphics.ImageFormat;
import android.graphics.Paint;
import android.hardware.Camera;
import android.os.Bundle;
import android.view.Gravity;
import android.view.Surface;
import android.view.SurfaceHolder;
import android.view.SurfaceView;
import android.view.View;
import android.widget.Button;
import android.widget.FrameLayout;
import android.widget.LinearLayout;
import android.widget.TextView;

import com.google.zxing.BinaryBitmap;
import com.google.zxing.PlanarYUVLuminanceSource;
import com.google.zxing.ReaderException;
import com.google.zxing.common.HybridBinarizer;
import com.google.zxing.qrcode.QRCodeReader;

import java.io.IOException;
import java.util.List;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

@SuppressWarnings("deprecation")
public final class ScanActivity extends Activity implements SurfaceHolder.Callback {
    private final ExecutorService decoder = Executors.newSingleThreadExecutor();
    private FrameLayout previewFrame;
    private SurfaceView preview;
    private TextView hint;
    private Camera camera;
    private boolean resumed;

    @Override protected void onCreate(Bundle state) {
        super.onCreate(state);
        LinearLayout root = Ui.column(this);
        root.setBackgroundColor(Ui.CANVAS);
        setContentView(root);
        Ui.fitSystemBars(this, root);

        LinearLayout page = Ui.column(this);
        page.setPadding(dp(20), dp(18), dp(20), dp(18));
        root.addView(page, new LinearLayout.LayoutParams(-1, -1));
        LinearLayout titleRow = new LinearLayout(this);
        titleRow.setGravity(Gravity.CENTER_VERTICAL);
        titleRow.addView(Ui.text(this, "扫码配对", 23, Ui.INK, true), new LinearLayout.LayoutParams(0, -2, 1));
        Button close = Ui.button(this, "返回", false);
        close.setOnClickListener(view -> finish());
        titleRow.addView(close, new LinearLayout.LayoutParams(dp(68), -2));
        page.addView(titleRow);

        previewFrame = new FrameLayout(this);
        previewFrame.setBackground(Ui.surface(this, 0xff1b2e27, 16, 0));
        previewFrame.setClipToOutline(true);
        LinearLayout.LayoutParams previewSpace = new LinearLayout.LayoutParams(-1, 0, 1);
        previewSpace.topMargin = dp(14);
        page.addView(previewFrame, previewSpace);
        preview = new SurfaceView(this);
        previewFrame.addView(preview, new FrameLayout.LayoutParams(-1, -1, Gravity.CENTER));
        previewFrame.addView(new Guide(), new FrameLayout.LayoutParams(-1, -1));
        preview.getHolder().addCallback(this);

        hint = Ui.text(this, "把电脑接收端上的二维码放进框内", 14, Ui.MUTED, false);
        hint.setGravity(Gravity.CENTER);
        hint.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);
        LinearLayout.LayoutParams hintSpace = new LinearLayout.LayoutParams(-1, -2);
        hintSpace.topMargin = dp(14);
        page.addView(hint, hintSpace);
    }

    @Override protected void onResume() {
        super.onResume();
        resumed = true;
        startCamera();
    }

    @Override protected void onPause() {
        resumed = false;
        stopCamera();
        super.onPause();
    }

    @Override protected void onDestroy() {
        decoder.shutdownNow();
        super.onDestroy();
    }

    @Override public void surfaceCreated(SurfaceHolder holder) { startCamera(); }
    @Override public void surfaceChanged(SurfaceHolder holder, int format, int width, int height) { }
    @Override public void surfaceDestroyed(SurfaceHolder holder) { stopCamera(); }

    private void startCamera() {
        if (!resumed || camera != null || !preview.getHolder().getSurface().isValid()) return;
        try {
            Camera.CameraInfo info = new Camera.CameraInfo();
            int back = backCamera(info);
            if (back < 0) {
                cameraUnavailable();
                return;
            }

            camera = Camera.open(back);
            camera.setErrorCallback((error, source) -> {
                if (camera == source) {
                    stopCamera();
                    cameraUnavailable();
                }
            });
            Camera.Parameters parameters = camera.getParameters();
            Camera.Size size = suitablePreview(parameters);
            parameters.setPreviewSize(size.width, size.height);
            parameters.setPreviewFormat(ImageFormat.NV21);
            List<String> focusModes = parameters.getSupportedFocusModes();
            boolean auto = focusModes != null && focusModes.contains(Camera.Parameters.FOCUS_MODE_AUTO);
            boolean continuous = focusModes != null && focusModes.contains(Camera.Parameters.FOCUS_MODE_CONTINUOUS_PICTURE);
            if (continuous) parameters.setFocusMode(Camera.Parameters.FOCUS_MODE_CONTINUOUS_PICTURE);
            else if (auto) parameters.setFocusMode(Camera.Parameters.FOCUS_MODE_AUTO);
            camera.setParameters(parameters);

            int rotation = getWindowManager().getDefaultDisplay().getRotation();
            int degrees = rotation == Surface.ROTATION_90 ? 90 : rotation == Surface.ROTATION_180 ? 180 : rotation == Surface.ROTATION_270 ? 270 : 0;
            int orientation = (info.orientation - degrees + 360) % 360;
            camera.setDisplayOrientation(orientation);
            Camera current = camera;
            previewFrame.post(() -> {
                if (camera == current) scalePreview(size, orientation);
            });
            camera.setPreviewDisplay(preview.getHolder());
            camera.startPreview();
            if (auto && !continuous) autofocus(current);
            nextFrame(current, size);
        } catch (RuntimeException | IOException error) {
            stopCamera();
            cameraUnavailable();
        }
    }

    private void cameraUnavailable() {
        hint.setText("无法打开相机。返回后可以选择「输入地址」。");
        hint.setTextColor(Ui.ERROR);
    }

    private int backCamera(Camera.CameraInfo info) {
        int count = Camera.getNumberOfCameras();
        for (int i = 0; i < count; i++) {
            Camera.getCameraInfo(i, info);
            if (info.facing == Camera.CameraInfo.CAMERA_FACING_BACK) return i;
        }
        return -1;
    }

    private Camera.Size suitablePreview(Camera.Parameters parameters) {
        Camera.Size best = parameters.getPreviewSize();
        int difference = Integer.MAX_VALUE;
        List<Camera.Size> supported = parameters.getSupportedPreviewSizes();
        if (supported == null) return best;
        for (Camera.Size candidate : supported) {
            int score = Math.abs(candidate.width - 960) + Math.abs(candidate.height - 720);
            if (score < difference) {
                difference = score;
                best = candidate;
            }
        }
        return best;
    }

    private void scalePreview(Camera.Size size, int orientation) {
        boolean rotated = orientation % 180 != 0;
        int width = rotated ? size.height : size.width;
        int height = rotated ? size.width : size.height;
        float scale = Math.max((float) previewFrame.getWidth() / width,
                (float) previewFrame.getHeight() / height);
        if (scale <= 0) return;
        preview.setLayoutParams(new FrameLayout.LayoutParams(Math.round(width * scale),
                Math.round(height * scale), Gravity.CENTER));
    }

    private void autofocus(Camera source) {
        if (camera != source) return;
        try {
            source.autoFocus((success, current) -> preview.postDelayed(() -> autofocus(current), 1400));
        } catch (RuntimeException ignored) { }
    }

    private void nextFrame(Camera source, Camera.Size size) {
        if (camera != source || decoder.isShutdown()) return;
        source.setOneShotPreviewCallback((pixels, current) -> {
            if (camera != current || decoder.isShutdown()) return;
            decoder.execute(() -> {
                String result = decode(pixels, size.width, size.height);
                runOnUiThread(() -> {
                    if (camera != current || isFinishing()) return;
                    String address = PairingAddress.parse(result);
                    if (address != null) {
                        setResult(RESULT_OK, new Intent().putExtra("address", address));
                        finish();
                    } else {
                        if (result != null) hint.setText("请扫描「手机传文字」电脑接收端的二维码");
                        preview.postDelayed(() -> nextFrame(current, size), 110);
                    }
                });
            });
        });
    }

    private static String decode(byte[] pixels, int width, int height) {
        if (pixels == null || pixels.length < width * height) return null;
        int side = Math.min(width, height) * 3 / 4;
        String centered = decodeRegion(pixels, width, height, (width - side) / 2, (height - side) / 2, side, side);
        return centered != null ? centered : decodeRegion(pixels, width, height, 0, 0, width, height);
    }

    private static String decodeRegion(byte[] data, int width, int height, int left, int top, int cropWidth, int cropHeight) {
        PlanarYUVLuminanceSource source = new PlanarYUVLuminanceSource(data, width, height, left, top, cropWidth, cropHeight, false);
        try { return new QRCodeReader().decode(new BinaryBitmap(new HybridBinarizer(source))).getText(); }
        catch (ReaderException noCode) { return null; }
    }

    private void stopCamera() {
        Camera previous = camera;
        camera = null;
        if (previous == null) return;
        try {
            previous.setPreviewCallback(null);
            previous.stopPreview();
        } catch (RuntimeException ignored) {
        } finally {
            previous.release();
        }
    }

    private int dp(float amount) { return Ui.dp(this, amount); }

    private final class Guide extends View {
        private final Paint paint = new Paint(Paint.ANTI_ALIAS_FLAG);

        Guide() { super(ScanActivity.this); }

        @Override protected void onDraw(Canvas canvas) {
            float size = Math.min(dp(248), Math.min(getWidth(), getHeight()) * 0.73f);
            float left = (getWidth() - size) / 2;
            float top = (getHeight() - size) / 2;
            float right = left + size;
            float bottom = top + size;
            paint.setColor(0x78000000);
            canvas.drawRect(0, 0, getWidth(), top, paint);
            canvas.drawRect(0, bottom, getWidth(), getHeight(), paint);
            canvas.drawRect(0, top, left, bottom, paint);
            canvas.drawRect(right, top, getWidth(), bottom, paint);
            paint.setColor(Color.WHITE);
            paint.setStrokeWidth(dp(3));
            paint.setStrokeCap(Paint.Cap.ROUND);
            float corner = dp(23);
            for (int x = 0; x < 2; x++) {
                for (int y = 0; y < 2; y++) {
                    float px = x == 0 ? left : right;
                    float py = y == 0 ? top : bottom;
                    canvas.drawLine(px, py, px + (x == 0 ? corner : -corner), py, paint);
                    canvas.drawLine(px, py, px, py + (y == 0 ? corner : -corner), paint);
                }
            }
        }
    }
}
