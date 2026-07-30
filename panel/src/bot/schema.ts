function object(value: unknown): Record<string, unknown> | null {
  return value != null && typeof value === "object" && !Array.isArray(value)
    ? (value as Record<string, unknown>)
    : null;
}

function validate(
  schemaValue: unknown,
  value: unknown,
  path: string,
): string | null {
  const schema = object(schemaValue);
  if (!schema || typeof schema.type !== "string")
    return `${path}:unsupported_schema`;
  if (Array.isArray(schema.enum) && !schema.enum.some((item) => item === value))
    return `${path}:not_in_enum`;

  if (schema.type === "string") {
    if (typeof value !== "string") return `${path}:expected_string`;
    if (typeof schema.maxLength === "number" && value.length > schema.maxLength)
      return `${path}:too_long`;
    if (typeof schema.minLength === "number" && value.length < schema.minLength)
      return `${path}:too_short`;
    return null;
  }
  if (schema.type === "integer") {
    if (typeof value !== "number" || !Number.isInteger(value))
      return `${path}:expected_integer`;
    if (typeof schema.minimum === "number" && value < schema.minimum)
      return `${path}:below_minimum`;
    if (typeof schema.maximum === "number" && value > schema.maximum)
      return `${path}:above_maximum`;
    return null;
  }
  if (schema.type === "array") {
    if (!Array.isArray(value)) return `${path}:expected_array`;
    if (typeof schema.minItems === "number" && value.length < schema.minItems)
      return `${path}:too_few_items`;
    if (typeof schema.maxItems === "number" && value.length > schema.maxItems)
      return `${path}:too_many_items`;
    for (let index = 0; index < value.length; index += 1) {
      const error = validate(schema.items, value[index], `${path}[${index}]`);
      if (error) return error;
    }
    return null;
  }
  if (schema.type === "object") {
    const source = object(value);
    if (!source) return `${path}:expected_object`;
    const properties = object(schema.properties) ?? {};
    const required = Array.isArray(schema.required)
      ? schema.required.filter(
          (item): item is string => typeof item === "string",
        )
      : [];
    const missing = required.find((key) => !Object.hasOwn(source, key));
    if (missing) return `${path}.${missing}:required`;
    if (schema.additionalProperties === false) {
      const extra = Object.keys(source).find(
        (key) => !Object.hasOwn(properties, key),
      );
      if (extra) return `${path}.${extra}:unknown_property`;
    }
    for (const [key, item] of Object.entries(source)) {
      if (!Object.hasOwn(properties, key)) continue;
      const error = validate(properties[key], item, `${path}.${key}`);
      if (error) return error;
    }
    return null;
  }
  return `${path}:unsupported_type`;
}

export function validateToolArguments(
  schema: Record<string, unknown>,
  value: unknown,
): string | null {
  return validate(schema, value, "arguments");
}
