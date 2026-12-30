// Choose a new password from the emailed link. Opening the link sends nothing: mail scanners open links,
// and the token must only be spent when the person submits.
import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { Navigate, useNavigate, useSearchParams } from "react-router";
import { z } from "zod";

import { ApiError, data } from "../../api/client";
import { useApi } from "../../api/context";
import { AuthScreen } from "../../components/AuthScreen";
import type { ForgotState } from "./Forgot";
import { GiveCode } from "./GiveCode";
import { FormError } from "../../components/FormError";
import { Stack, SubmitButton, TextField } from "./fields";
import { codeOf, messageOf } from "../../api/messages";
import { MIN_PASSWORD_LENGTH, RULES } from "./rules";
import { WithOptions } from "../../components/WithOptions";
import { useSubmitOnce } from "../../api/useSubmitOnce";
import { forgetPreviousSession } from "./session";

const PASSWORD_CHANGED = "Your password was changed. You are signed in.";

const form = z
  .object({
    password: z.string().min(MIN_PASSWORD_LENGTH, { error: RULES.short }),
    confirm_password: z.string(),
  })
  .refine((f) => f.password === f.confirm_password, { error: RULES.mismatch, path: ["confirm_password"] });
type Form = z.infer<typeof form>;

export function Reset() {
  const [params] = useSearchParams();
  const tokenHash = params.get("token_hash");
  return (
    <WithOptions>
      {(options) => {
        if (!options.reset_enabled) return <Navigate to="/sign-in" replace />;
        if (!tokenHash) {
          const state: ForgotState = { error: "That link is not valid. Ask for a new one." };
          return <Navigate to="/forgot" replace state={state} />;
        }
        return <ResetForm tokenHash={tokenHash} />;
      }}
    </WithOptions>
  );
}

function ResetForm({ tokenHash }: { tokenHash: string }) {
  const api = useApi();
  const queryClient = useQueryClient();
  const navigate = useNavigate();
  const {
    register,
    handleSubmit,
    formState: { errors },
  } = useForm<Form>({ resolver: zodResolver(form) });

  // The link was good, and the person has two-step sign-in: the password is changed once their code is.
  const [chosen, setChosen] = useState<Form | null>(null);

  const goOn = async () => {
    forgetPreviousSession(queryClient);
    await navigate("/", { replace: true, state: { toast: PASSWORD_CHANGED } });
  };
  const giveCode = useMutation({
    mutationFn: (code: string) =>
      data(api.POST("/api/auth/reset/code", { body: { password: "", confirm_password: "", ...chosen, code } })),
    onSuccess: goOn,
  });
  const reset = useMutation({
    mutationFn: (body: Form) => data(api.POST("/api/auth/reset", { body: { ...body, token_hash: tokenHash } })),
    onSuccess: goOn,
    onError: async (error, body) => {
      if (codeOf(error) === "code-needed") setChosen(body);
      if (codeOf(error) === "link-invalid") {
        const state: ForgotState = { error: messageOf(error) };
        await navigate("/forgot", { replace: true, state });
      } else if (error instanceof ApiError && error.status === 404) {
        await navigate("/sign-in", { replace: true });
      }
    },
  });
  const submit = useSubmitOnce(reset);

  if (chosen) {
    return (
      <GiveCode
        button="Change password"
        give={giveCode}
        // The link is spent: another try starts with a new one.
        onBack={() => void navigate("/forgot", { replace: true })}
      />
    );
  }
  return (
    <AuthScreen intro="Choose a new password.">
      <FormError message={reset.isError ? messageOf(reset.error) : null} />
      <Stack
        onSubmit={() => {
          void handleSubmit((body) => {
            submit(body);
          })();
        }}
      >
        <TextField
          label="New password"
          type="password"
          autoComplete="new-password"
          startHere
          registration={register("password")}
          error={errors.password?.message}
        />
        <TextField
          label="Confirm password"
          type="password"
          autoComplete="new-password"
          registration={register("confirm_password")}
          error={errors.confirm_password?.message}
        />
        <SubmitButton pending={reset.isPending}>Change password</SubmitButton>
      </Stack>
    </AuthScreen>
  );
}
