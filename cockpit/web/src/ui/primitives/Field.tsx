import {
  FieldError,
  Input,
  Label,
  SearchField as AriaSearchField,
  Text,
  TextField as AriaTextField,
  type SearchFieldProps,
  type TextFieldProps,
} from "react-aria-components";
import { Search, X } from "lucide-react";
import { Button } from "./Button";

export function TextField({
  label,
  description,
  errorMessage,
  placeholder,
  name,
  className,
  ...props
}: Omit<TextFieldProps, "className"> & {
  label: string;
  description?: string;
  errorMessage?: string;
  placeholder?: string;
  name: string;
  className?: string;
}) {
  return (
    <AriaTextField {...props} name={name} className={`ui-field ${className ?? ""}`.trim()}>
      <Label>{label}</Label>
      <Input placeholder={placeholder} />
      {description ? <Text slot="description">{description}</Text> : null}
      <FieldError>{errorMessage}</FieldError>
    </AriaTextField>
  );
}

export function SearchField({
  label,
  placeholder,
  className,
  name = "query",
  ...props
}: Omit<SearchFieldProps, "className" | "aria-label"> & {
  label: string;
  placeholder: string;
  className?: string;
  name?: string;
}) {
  return (
    <AriaSearchField {...props} aria-label={label} className={`ui-search-field ${className ?? ""}`.trim()}>
      <Search size={15} aria-hidden="true" />
      <Input name={name} autoComplete="off" placeholder={placeholder} />
      <Button slot="clear" variant="quiet" size="small" aria-label="清空搜索" className="ui-search-clear">
        <X size={13} aria-hidden="true" />
      </Button>
    </AriaSearchField>
  );
}
