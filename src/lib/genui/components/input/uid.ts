export const uid = (prefix: string) => `genui-${prefix}-${Math.random().toString(36).slice(2, 9)}`;
