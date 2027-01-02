# EwP Waveform · G24–G28 / R16

## PL · Ocena wizualna

W przeglądarce i przez API sprawdziłem zapis, przełączanie planów, historię
i położenie przycisku. Do oceny wyglądu przygotowałem dwa nieme filmy.

- **Porownanie.mp4** pokazuje te same pięć fragmentów w obu stylach.
  U góry jest wersja skalowana, na dole środkowa. Porównaj ruch na brzegach,
  wysokość obu głosów i zachowanie w pauzach.
- **Szczyty.mp4** pokazuje pełne kadry wstążek bez zmiany skali.
  W każdym ujęciu obraz zatrzymuje się na dwie sekundy, żeby ułatwić ocenę
  kształtu i odstępu od ramki. Oryginały MOV mają ciągły ruch.

## EN · Visual review

I checked saving, switching plans, history and button position in the browser
and through the API. Two silent clips are ready for visual review.

- **Porownanie.mp4** shows the same five excerpts in both styles, scaled above
  and centered below. Compare edge motion, speaker heights and pauses.
- **Szczyty.mp4** preserves the original ribbon dimensions. Each shot pauses
  for two seconds to show the peak shape and frame margin. The MOV masters
  play continuously.

<details>
<summary>Scenariusz regresji dla testera · Regression scenario for testers</summary>

## PL · Kolejka testowa

1. **G26.** Ustaw „Refined Ribbon · skalowany”, kolor, ruch w ciszy,
   MP4 i rezerwę. Zapisz profil, zmień ustawienia i nadpisz go. Wybierz inny
   profil i wróć do pierwszego. Sprawdź wszystkie pięć ustawień.
2. **G25.** Dodaj pierwszy WAV do tabeli. Drugi WAV pozostaw w szkicu.
   Zapisz plan. Wybierz „Nowa kolejka”, dodaj inny plik i zapisz drugi plan.
   Sprawdź przełączanie planów, kolejność i ustawienia po restarcie.
3. **R11–R13.** Ustaw na obu ścieżkach jednego odcinka wstążkę skalowaną,
   różne kolory i MP4. Sprawdź podobieństwo wysokości przy zwykłej mowie
   oraz kształt i marginesy głośnych szczytów. W nowym folderze porównaj
   ten sam fragment z „Ribbon Centered · środek”. Sprawdź aktywność brzegów.
4. **G24.** Kliknij „Pokaż w folderze” przy drugim wyniku. Przycisk pozostaje
   w miejscu, krótki status pojawia się nad nim i znika po otwarciu.
5. **G25.** Usuń jeden testowy wpis historii, także po błędzie, jeśli masz taki
   przykład. Sprawdź pliki w folderze, pozostałą historię, plany i profile.
   Pełne czyszczenie testuj tylko na zbędnej historii.

## EN · Test queue

1. **G26.** Choose Refined Ribbon · scaled, color, quiet motion, MP4 and reserve.
   Save, edit and overwrite a profile. Switch profiles and check all five values.
2. **G25.** Add one WAV to the queue and leave another in the draft. Save the
   plan. Start a new queue and save a different plan. Switch after restart and
   check both lists, order and settings.
3. **R11–R13.** Use the scaled ribbon on both tracks from one episode with
   separate colors and MP4. Compare ordinary speech, peaks and vertical margins.
   In a fresh destination try Ribbon Centered on the same passage. Check edge motion.
4. **G24.** Click Show in folder on the second result. The button should stay
   in place. A brief status appears above it and clears on success.
5. **G25.** Remove one test entry, including a failed run if available. Check the
   files, other history, plans and profiles. Only clear disposable history.

</details>
