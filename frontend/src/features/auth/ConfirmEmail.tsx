// The last step of an open sign-up: the code emailed to the person proves the address is theirs. The password goes with
// it, because the account keeps the one sent here (someone else may have typed this address first).
import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useForm } from "react-hook-form";
import { useNavigate } from "react-router";
import { z } from "zod";

import { data } from "../../api/client";
import { useApi } from "../../api/context";
import { messageOf } from "../../api/messages";
import { useSubmitOnce } from "../../api/useSubmitOnce";
import { AuthScreen } from "../../components/AuthScreen";
import { FormError } from "../../components/FormError";
import { Notice, Stack, SubmitButton, SwitchLine, TextField } from "./fields";
import { forgetPreviousSession } from "./session";

const form = z.object({ code: z.string().trim().min(1, { error: "Enter the code from the email." }) });
type Form = z.infer<typeof form>;

interface ConfirmEmailProps {
  email: string;
  password: string;
  /** Where the person goes once signed in. */
  next: string;
  onBack: () => void;
}

export function ConfirmEmail({ email, password, next, onBack }: ConfirmEmailProps) {
  const api = useApi();
  const queryClient = useQueryClient();
  const navigate = useNavigate();
  const {
    register,
    handleSubmit,
    formState: { errors },
  } = useForm<Form>({ resolver: zodResolver(form) });

  const again = useMutation({
    mutationFn: () => data(api.POST("/api/auth/sign-up/code", { body: { email } })),
  });
  const confirm = useMutation({
    mutationFn: ({ code }: Form) => data(api.POST("/api/auth/sign-up/confirm", { body: { email, code, password } })),
    onMutate: () => {
      again.reset();
    },
    onSuccess: async () => {
      forgetPreviousSession(queryClient);
      await navigate(next, { replace: true });
    },
  });
  const submit = useSubmitOnce(confirm);
  const failed = again.error ?? confirm.error;

  return (
    <AuthScreen intro={`Enter the code we emailed to ${email}.`}>
      {again.isSuccess && <Notice>A new code is on its way.</Notice>}
      <FormError message={failed && !again.isSuccess ? messageOf(failed) : null} />
      <Stack
        onSubmit={() => {
          void handleSubmit((body) => {
            submit(body);
          })();
        }}
      >
        <TextField
          label="Code"
          inputMode="numeric"
          autoComplete="one-time-code"
          startHere
          registration={register("code")}
          error={errors.code?.message}
        />
        <SubmitButton pending={confirm.isPending}>Confirm</SubmitButton>
      </Stack>
      <SwitchLine>No email? Look in spam. If you already have an account, sign in instead.</SwitchLine>
      <button
        type="button"
        disabled={again.isPending}
        onClick={() => {
          again.mutate();
        }}
      >
        Send a new code
      </button>
      <button type="button" onClick={onBack}>
        Back
      </button>
    </AuthScreen>
  );
}
