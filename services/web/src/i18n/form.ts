// The address form the text is written in, and the hook that gives t(key). The account's own form
// is provided by the app (FormProvider), and the signup's first step provides the form it has chosen
// locally, before there is an account.

import { createContext, useCallback, useContext } from "react";

import { translate, type Form, type Key } from "./he";

export const FormContext = createContext<Form>("p");

/** The form in use: the account's own, or the local choice on signup. Plural by default. */
export function useForm(): Form {
  return useContext(FormContext);
}

/** t(key) in the form in use. Values fill {name} placeholders. */
export function useT(): (key: Key, values?: Record<string, string | number>) => string {
  const form = useForm();
  return useCallback(
    (key: Key, values?: Record<string, string | number>) => translate(key, form, values),
    [form],
  );
}
