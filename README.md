# Symulator transmisji danych w systemie ARQ

Projekt realizowany w ramach przedmiotu **Niezawodność i diagnostyka układów cyfrowych 2** (Politechnika Wrocławska, W04N).

Aplikacja stanowi autorski symulator transmisji danych napisany w języku Python, umożliwiający badanie wpływu zakłóceń kanałowych oraz mechanizmów detekcji błędów na niezawodność i wydajność przesyłania plików.

## Główne funkcjonalności

* **Własna struktura ramki transmisyjnej:** 7-bajtowy nagłówek (`0x7E` flaga startu, `Dst`, `Src`, `Type`, 2-bajtowy `SeqNum`, `Length`), sekcja danych użytecznych (domyślnie do `255 B`) oraz pole sumy kontrolnej (`1-4 B`).

* **Kody detekcyjne CRC:** Pełna implementacja wielomianowego obliczania i weryfikacji sum kontrolnych dla wariantów **CRC-4**, **CRC-8**, **CRC-16-CCITT** oraz **CRC-32**.

* **Modele kanału transmisyjnego (dwukierunkowe zaszumianie `DATA` oraz `ACK/NACK`):**

  * **BSC (*Binary Symmetric Channel*):** Bezpamięciowy kanał z niezależnym prawdopodobieństwem przekłamania pojedynczego bitu $p$.

  * **Model Gilberta-Elliotta (G-E):** Kanał z pamięcią (dwustanowy łańcuch Markowa ze stanami `G` - dobrym i `B` – złym) odwzorowujący błędy wiązkowe.

* **Protokoły ARQ:**

  * **Stop-and-Wait (**$W = 1$**):** Transmisja pojedynczych ramek z oczekiwaniem na `ACK`/`NACK`.

  * **Go-Back-N (**$W = 4$**):** Mechanizm przesuwnego okna nadawczego ze skumulowanymi potwierdzeniami `ACK` oraz ścisłą kontrolą kolejności po stronie odbiornika.

## Struktura projektu

```
Simulation-ARQ-Transmission/
├── src/
│   ├── frame.py          # Struktura ramki, serializacja nagłówka (7 B) i fragmentacja danych
│   ├── coding.py         # Implementacja algorytmów CRC-4, CRC-8, CRC-16 oraz CRC-32
│   ├── channel.py        # Modele kanału transmisyjnego (BSC oraz Gilberta-Elliotta)
│   └── receiver.py       # Logika odbiornika dla Stop-and-Wait oraz Go-Back-N
├── main.py               # Demonstracja działania obu protokołów na pliku testowym (10 KB)
├── test_ge.py            # Badanie Monte Carlo skuteczności kodów CRC w kanale BSC
├── test_bsc_1mb.py       # Testy wydajnościowe SW i GBN na pliku 1 MB w kanale BSC
├── test_ge_1mb.py        # Testy wydajnościowe SW i GBN na pliku 1 MB w kanale G-E
└── README.md             # Dokumentacja i instrukcja uruchomienia

```

## Wymagania

* **Python 3.8+**

* Projekt nie wymaga instalowania żadnych zewnętrznych bibliotek (korzysta wyłącznie z biblioteki standardowej Pythona: `struct`, `random`, `csv`, `os`, `time`).

## Uruchomienie projektu

Wszystkie skrypty należy uruchamiać z głównego katalogu repozytorium:

```
git clone https://github.com/sh0rt12/Simulation-ARQ-Transmission.git
cd Simulation-ARQ-Transmission

```

### 1. Demonstracja działania systemu (plik 10 KB)

Generuje plik `test_10KB.txt` (41 ramek) i uruchamia symulację kolejno dla protokołów **Stop-and-Wait** oraz **Go-Back-N** ($W = 4$) z podglądem przebiegu transmisji w konsoli oraz weryfikacją zgodności odebranego pliku:

```
python main.py

```

### 2. Analiza skuteczności kodów CRC w kanale BSC 

Wykonuje 1000 prób transmisji pojedynczej ramki (255 B danych) dla 12 progów zaszumienia $p$ oraz czterech wariantów CRC (`CRC-4`, `CRC-8`, `CRC-16`, `CRC-32`). Wyniki zapisuje do pliku `wyniki_testy-p.csv`:

```
python test_ge.py

```

### 3. Testy wydajnościowe na pliku 1 MB w kanale BSC

Generuje plik `test_1MB.txt` (4 113 ramek) i porównuje wydajność protokołów **Stop-and-Wait** oraz **Go-Back-N** ($W = 4$) dla czterech poziomów zaszumienia z kodem `CRC-16` oraz w teście porównawczym z `CRC-4`. Wyniki zapisuje do `wyniki_bsc_1mb.csv`:

```
python test_bsc_1mb.py

```

### 4. Testy wydajnościowe na pliku 1 MB w kanale Gilberta-Elliotta

Przeprowadza symulację przesyłania pliku `test_1MB.txt` (z kodem `CRC-16`) w czterech scenariuszach błędów wiązkowych o stałym średnim poziomie zakłóceń ($\overline{BER} \approx 0,0003$), monitorując udział stanu złego oraz rzeczywisty BER. Wyniki zapisuje do `wyniki_ge_1mb.csv`:

```
python test_ge_1mb.py

```

## Autorzy

* **Julia Kowalczyk**

* **Bartosz Niski**