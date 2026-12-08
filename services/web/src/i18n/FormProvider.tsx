import type { ReactNode } from "react";

import type { Form } from "./he";
import { FormContext } from "./form";

/** Gives everything below it the address form to write in. */
export function FormProvider({ form, children }: Readonly<{ form: Form; children: ReactNode }>) {
  return <FormContext.Provider value={form}>{children}</FormContext.Provider>;
}
