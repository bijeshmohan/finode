// The second step of signing in, or of a forgotten password: the code the person's authenticator app shows.
import { type UseMutationResult } from "@tanstack/react-query";
import { useState } from "react";

import { messageOf } from "../../api/messages";
import { useSubmitOnce } from "../../api/useSubmitOnce";
import { AuthScreen } from "../../components/AuthScreen";
import { CODE_LENGTH, CodeField } from "../../components/CodeField";
import { FormError } from "../../components/FormError";
import { useAuthOptions } from "../../hooks/options";
import { QuietButton, Stack, SubmitButton, SwitchLine } from "./fields";

interface GiveCodeProps {
  button: string;
  /** Sends the code, and goes on once it was right. */
  give: UseMutationResult<unknown, Error, string>;
  onBack: () => void;
}

export function GiveCode({ button, give, onBack }: GiveCodeProps) {
  const options = useAuthOptions();
  const [code, setCode] = useState("");
  const [stuck, setStuck] = useState(false);
  const submit = useSubmitOnce(give);
  const address = options.data?.support_email;
  return (
    <AuthScreen intro="Open your authenticator app and type the code for finode.">
      <FormError message={give.isError ? messageOf(give.error) : null} />
      <Stack
        onSubmit={() => {
          if (code.length === CODE_LENGTH) submit(code);
        }}
      >
        <CodeField label="Code" value={code} onChange={setCode} startHere />
        <SubmitButton pending={give.isPending || code.length < CODE_LENGTH}>{button}</SubmitButton>
      </Stack>
      {stuck ? (
        <SwitchLine>
          Without the app, only the person who runs this finode can let you in, once they know it is you.{" "}
          {address && <a href={`mailto:${address}`}>{address}</a>}
        </SwitchLine>
      ) : (
        <QuietButton
          onClick={() => {
            setStuck(true);
          }}
        >
          I can&apos;t get a code
        </QuietButton>
      )}
      <QuietButton onClick={onBack}>Back</QuietButton>
    </AuthScreen>
  );
}
