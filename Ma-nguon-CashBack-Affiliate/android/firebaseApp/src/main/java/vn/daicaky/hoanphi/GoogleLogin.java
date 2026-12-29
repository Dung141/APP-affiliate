package vn.daicaky.hoanphi;

import android.app.Activity;
import android.os.CancellationSignal;
import android.os.Handler;
import android.os.Looper;
import androidx.credentials.ClearCredentialStateRequest;
import androidx.credentials.Credential;
import androidx.credentials.CredentialManager;
import androidx.credentials.CredentialManagerCallback;
import androidx.credentials.GetCredentialRequest;
import androidx.credentials.GetCredentialResponse;
import androidx.credentials.exceptions.ClearCredentialException;
import androidx.credentials.exceptions.GetCredentialCancellationException;
import androidx.credentials.exceptions.GetCredentialException;
import androidx.credentials.exceptions.NoCredentialException;
import com.google.android.libraries.identity.googleid.GetSignInWithGoogleOption;
import com.google.android.libraries.identity.googleid.GoogleIdTokenCredential;
import com.google.firebase.auth.AuthCredential;
import com.google.firebase.auth.GoogleAuthProvider;
import java.util.concurrent.Executor;
import java.util.function.Consumer;

final class GoogleLogin {
    private final CredentialManager manager;
    private final Executor main = new Handler(Looper.getMainLooper())::post;
    private CancellationSignal pending;

    GoogleLogin(Activity activity) {
        manager = CredentialManager.create(activity);
    }

    void cancel() {
        if (pending != null) pending.cancel();
    }

    /** Failures are codes that AuthForm puts into words. */
    void choose(Activity activity, Consumer<AuthCredential> success, Consumer<String> failure) {
        CancellationSignal signal = new CancellationSignal();
        pending = signal;
        String webId = activity.getString(R.string.default_web_client_id);
        GetCredentialRequest request = new GetCredentialRequest.Builder()
                .addCredentialOption(new GetSignInWithGoogleOption.Builder(webId).build()).build();
        manager.getCredentialAsync(activity, request, signal, main,
                new CredentialManagerCallback<GetCredentialResponse, GetCredentialException>() {
            @Override public void onResult(GetCredentialResponse response) {
                if (signal.isCanceled()) return;
                pending = null;
                Credential credential = response.getCredential();
                if (!GoogleIdTokenCredential.TYPE_GOOGLE_ID_TOKEN_CREDENTIAL.equals(credential.getType())) {
                    failure.accept("GOOGLE_UNREADABLE");
                    return;
                }
                AuthCredential google;
                try {
                    String token = GoogleIdTokenCredential.createFrom(credential.getData()).getIdToken();
                    google = GoogleAuthProvider.getCredential(token, null);
                } catch (Exception invalidCredential) {
                    failure.accept("GOOGLE_UNREADABLE");
                    return;
                }
                success.accept(google);
            }

            @Override public void onError(GetCredentialException error) {
                if (signal.isCanceled()) return;
                pending = null;
                if (error instanceof GetCredentialCancellationException) failure.accept("CANCELLED");
                else failure.accept(error instanceof NoCredentialException ? "GOOGLE_NONE" : "GOOGLE_OPEN");
            }
        });
    }

    /** Google forgets which account was used. Runs the action when it could not. */
    void clear(Runnable failed) {
        manager.clearCredentialStateAsync(new ClearCredentialStateRequest(), null, main,
                new CredentialManagerCallback<Void, ClearCredentialException>() {
            @Override public void onResult(Void ignored) {}
            @Override public void onError(ClearCredentialException error) { failed.run(); }
        });
    }
}
