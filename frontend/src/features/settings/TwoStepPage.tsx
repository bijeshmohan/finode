// Two-step sign-in: the key for an authenticator app (scanned, copied, or opened in the app on this device) and the first
// code from it turn it on; a code turns it off again.
import { useEffect, useRef, useState } from "react";

import { codeOf, messageOf } from "../../api/messages";
import { BackLink } from "../../components/BackLink";
import { CODE_LENGTH, CodeField } from "../../components/CodeField";
import { Icon } from "../../components/Icon";
import { LoadError } from "../../components/LoadError";
import look from "../../components/Page.module.css";
import { InBar } from "../../components/TopBar";
import { useGoBack } from "../../hooks/trail";
import { useToast } from "../../hooks/toast";
import { CopyButton } from "./CopyButton";
import { useStartTwoStep, useTurnTwoStep, useTwoStep } from "./queries";
import styles from "./Settings.module.css";

function CodeForm({
  button,
  factorId,
  done,
  onStale,
}: {
  button: string;
  factorId?: string | undefined;
  done: string;
  onStale?: () => void;
}) {
  const turn = useTurnTwoStep();
  const toast = useToast();
  const goBack = useGoBack();
  const [code, setCode] = useState("");
  return (
    <form
      className={styles.step}
      noValidate
      onSubmit={(event) => {
        event.preventDefault();
        if (code.length < CODE_LENGTH || turn.isPending) return;
        turn.mutate(
          { code, factorId },
          {
            onSuccess: (answer) => {
              if (answer.on !== Boolean(factorId)) return;
              toast(done);
              goBack("/settings");
            },
            onError: (error) => {
              setCode("");
              if (codeOf(error) === "start-again") onStale?.();
            },
          },
        );
      }}
    >
      <CodeField label="The code it shows" value={code} onChange={setCode} />
      {turn.isError && (
        <p className={styles.error} role="alert">
          {messageOf(turn.error)}
        </p>
      )}
      {!factorId && turn.data?.on && (
        <p className={styles.error} role="alert">
          It could not be turned off just now. Try again in a moment.
        </p>
      )}
      <button type="submit" className={styles.primary} disabled={code.length < CODE_LENGTH || turn.isPending}>
        {button}
      </button>
    </form>
  );
}

function TurnOn() {
  const start = useStartTwoStep();
  const { mutate } = start;
  // Asked for once, also where React mounts twice while developing: each ask makes a new key.
  const asked = useRef(false);
  useEffect(() => {
    /* v8 ignore next -- @preserve: React mounts twice only while developing */
    if (asked.current) return;
    asked.current = true;
    mutate();
  }, [mutate]);
  if (start.isError) {
    return (
      <LoadError
        error={start.error}
        onRetry={() => {
          mutate();
        }}
      />
    );
  }
  const key = start.data;
  if (!key) return null;
  return (
    <>
      <div className={styles.step}>
        <p>
          Scan this with an authenticator app, then type the code it shows. From then on, signing in asks for a code
          after your password.
        </p>
        <div className={styles.qr}>
          <svg
            viewBox={`0 0 ${String(key.qr_size)} ${String(key.qr_size)}`}
            shapeRendering="crispEdges"
            role="img"
            aria-label="The code to scan"
          >
            <path d={key.qr_path} />
          </svg>
        </div>
        <p>
          <a href={key.uri}>Open it in an app on this device</a>, or copy the key:
        </p>
        <div className={styles.copyRow}>
          <code id="two-step-key" className={styles.secret}>
            {key.secret.match(/.{1,4}/g)?.join(" ")}
          </code>
          <CopyButton text={key.secret} label="Copy" target="two-step-key" />
        </div>
      </div>
      <CodeForm
        key={key.factor_id}
        button="Turn on"
        factorId={key.factor_id}
        done="Two-step sign-in is on"
        onStale={() => {
          mutate();
        }}
      />
      <div className={styles.step}>
        <p className={styles.muted}>
          Your other devices are asked to sign in again. Keep the app when you change phones: without it, only the
          person who runs this finode can let you back in.
        </p>
      </div>
    </>
  );
}

export function TwoStepPage() {
  const query = useTwoStep();
  return (
    <>
      <InBar>
        <BackLink className={look.back} to="/settings">
          <Icon name="back" />
          Settings
        </BackLink>
      </InBar>
      <div className={look.pageHead}>
        <h1>Two-step sign-in</h1>
      </div>
      {query.isError && <LoadError error={query.error} onRetry={() => void query.refetch()} />}
      {query.data &&
        (query.data.on ? (
          <>
            <div className={styles.step}>
              <p>It is on: signing in asks for a code from your authenticator app. To turn it off, type the code.</p>
            </div>
            <CodeForm key="off" button="Turn off" done="Two-step sign-in is off" />
          </>
        ) : (
          <TurnOn />
        ))}
    </>
  );
}
