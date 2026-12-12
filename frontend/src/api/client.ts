export async function request<T>(path: string): Promise<T> {
  const response = await fetch(path);
  return response.json();
}
