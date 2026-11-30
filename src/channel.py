#src/channel.py

import random

class ChannelModel:
  BSC = "BSC"
  GILBERT_ELLIOTT = "GILBERT_ELLIOTT"

class Channel:

  def __init__(
      self,
      model: str = ChannelModel.BSC,
      p: float = 0.001,
      p_good: float = 0.0001,  # Prawdopodobieństwo błędu w stanie DOBRYM (G)
      p_bad: float = 0.2,  # Prawdopodobieństwo błędu w stanie ZŁYM (B)
      p_gb: float = 0.002,  # Szansa przejścia ze stanu G -> B (początek serii błędów)
      p_bg: float = 0.05,  # Szansa powrotu ze stanu B -> G (koniec serii błędów) ; wszystkie prawdopodobienstwa sa przykladowe
  ):
    self.model = model
    self.p = p

    # Parametry dla modelu Gilberta-Elliotta
    self.p_good = p_good
    self.p_bad = p_bad
    self.p_gb = p_gb
    self.p_bg = p_bg
    self.state = "G"  # Zaczynamy w stanie dobrym

  def apply_noise(self, data: bytes) -> bytes:
    if not data:
      return data

    corrupted = bytearray(data)

    for byte_idx in range(len(corrupted)):
      byte_val = corrupted[byte_idx]

      for bit_idx in range(8):
        # Wybór prawdopodobieństwa błędu dla bieżącego bitu
        if self.model == ChannelModel.GILBERT_ELLIOTT:
          # Aktualizacja stanu kanału przed każdym bitem
          if self.state == "G":
            if random.random() < self.p_gb:
              self.state = "B"
          else:
            if random.random() < self.p_bg:
              self.state = "G"

          current_p = self.p_good if self.state == "G" else self.p_bad
        else:
          # Klasyczny kanał BSC (stałe prawdopodobieństwo p)
          current_p = self.p

        # Losowanie przekłamania bitu
        if random.random() < current_p:
          byte_val ^= 1 << (7 - bit_idx)

      corrupted[byte_idx] = byte_val

    return bytes(corrupted)