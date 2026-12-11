/* Anonimizador.exe: abre el programa con el Python que viaja dentro de la carpeta. No instala nada. */
#include <windows.h>
#include <wchar.h>

static void aviso(const wchar_t *texto) {
    MessageBoxW(NULL, texto, L"Anonimizador Jur\x00eddico", MB_OK | MB_ICONERROR);
}

int WINAPI wWinMain(HINSTANCE inst, HINSTANCE previa, PWSTR orden, int mostrar) {
    (void)inst; (void)previa; (void)orden; (void)mostrar;
    wchar_t dir[MAX_PATH], exe[MAX_PATH + 64], guion[MAX_PATH + 64], linea[3 * MAX_PATH];
    DWORD n = GetModuleFileNameW(NULL, dir, MAX_PATH);
    if (n == 0 || n >= MAX_PATH) {
        aviso(L"La carpeta est\x00e1 en una ruta demasiado larga. Mu\x00e9vala, por ejemplo, a Documentos.");
        return 1;
    }
    wchar_t *barra = wcsrchr(dir, L'\\');
    if (barra) *barra = 0;
    swprintf(exe, MAX_PATH + 64, L"%ls\\runtime\\pythonw.exe", dir);
    swprintf(guion, MAX_PATH + 64, L"%ls\\app\\servidor.py", dir);
    if (GetFileAttributesW(exe) == INVALID_FILE_ATTRIBUTES || GetFileAttributesW(guion) == INVALID_FILE_ATTRIBUTES) {
        aviso(L"Faltan archivos del programa. Descomprima la carpeta completa (clic derecho, Extraer todo) "
              L"y abra Anonimizador.exe desde la carpeta extra\x00edda, no desde dentro del .zip.");
        return 1;
    }
    swprintf(linea, 3 * MAX_PATH, L"\"%ls\" -E -s \"%ls\"", exe, guion);
    STARTUPINFOW si;
    PROCESS_INFORMATION pi;
    ZeroMemory(&si, sizeof si);
    si.cb = sizeof si;
    ZeroMemory(&pi, sizeof pi);
    if (!CreateProcessW(exe, linea, NULL, NULL, FALSE, 0, NULL, dir, &si, &pi)) {
        aviso(L"Windows no permiti\x00f3 abrir el programa. Revise si el antivirus bloque\x00f3 la carpeta runtime.");
        return 1;
    }
    CloseHandle(pi.hThread);
    CloseHandle(pi.hProcess);
    return 0;
}
