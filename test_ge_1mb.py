#test_ge_1mb.py

import csv
import os
import random
import struct
import time
from src.channel import Channel, ChannelModel
from src.coding import CRCCalculator
from src.frame import DataFragmenter, Frame, FrameType
from src.receiver import Receiver


class MonitoredGEChannel(Channel):
    """Rozszerzenie Channel zliczające rzeczywisty udział stanu B i zmierzony BER."""

    def __init__(self, p_good, p_bad, p_gb, p_bg):
        super().__init__(
            model=ChannelModel.GILBERT_ELLIOTT,
            p_good=p_good,
            p_bad=p_bad,
            p_gb=p_gb,
            p_bg=p_bg,
        )
        self.total_bits = 0
        self.bad_state_bits = 0
        self.flipped_bits = 0

    def apply_noise(self, data: bytes) -> bytes:
        if not data:
            return data

        corrupted = bytearray(data)
        rand = random.random
        state = self.state
        p_gb = self.p_gb
        p_bg = self.p_bg
        p_good = self.p_good
        p_bad = self.p_bad

        total_bits = self.total_bits
        bad_bits = self.bad_state_bits
        flipped = self.flipped_bits

        for byte_idx in range(len(corrupted)):
            byte_val = corrupted[byte_idx]
            for bit_idx in range(8):
                total_bits += 1
                if state == "G":
                    if rand() < p_gb:
                        state = "B"
                else:
                    if rand() < p_bg:
                        state = "G"

                if state == "B":
                    bad_bits += 1
                    current_p = p_bad
                else:
                    current_p = p_good

                if rand() < current_p:
                    byte_val ^= 1 << (7 - bit_idx)
                    flipped += 1
            corrupted[byte_idx] = byte_val

        self.state = state
        self.total_bits = total_bits
        self.bad_state_bits = bad_bits
        self.flipped_bits = flipped
        return bytes(corrupted)

    def get_stats(self):
        if self.total_bits == 0:
            return 0.0, 0.0
        bad_share_pct = (self.bad_state_bits / self.total_bits) * 100.0
        measured_ber = self.flipped_bits / self.total_bits
        return bad_share_pct, measured_ber


def get_or_create_1mb_file(filename="test_1MB.txt") -> bytes:
    target_size = 1024 * 1024  # Dokładnie 1 MB (1 048 576 B)
    if not os.path.exists(filename) or os.path.getsize(filename) != target_size:
        pattern = b"Symulacja transmisji ARQ (BSC / G-E) - testowy blok danych 1MB. "
        content = (pattern * (target_size // len(pattern) + 1))[:target_size]
        with open(filename, "wb") as f:
            f.write(content)
        print(f"[INFO] Wygenerowano plik {filename} ({len(content)} B)")
    with open(filename, "rb") as f:
        return f.read()


def compare_files(original: bytes, received: bytes):
    is_identical = original == received
    min_len = min(len(original), len(received))
    diff_bytes = sum(1 for a, b in zip(original[:min_len], received[:min_len]) if a != b)
    diff_bytes += abs(len(original) - len(received))
    return is_identical, diff_bytes


def run_sw_ge(frames, original_data, params, crc):
    channel = MonitoredGEChannel(**params)
    receiver = Receiver(crc)

    received_chunks = []
    total_sent = 0
    total_retrans = 0
    nack_by_receiver = 0
    corrupted_responses = 0
    valid_acks = 0

    for frame in frames:
        success = False
        frame_stored = False

        while not success:
            total_sent += 1
            raw_stream = frame.build_full_frame(crc)
            noisy_stream = channel.apply_noise(raw_stream)

            resp_bytes = receiver.receive_frame(noisy_stream)

            if resp_bytes[3] == FrameType.ACK:
                if not frame_stored and len(noisy_stream) >= 7:
                    _, _, _, _, _, length = struct.unpack("!BBBBHB", noisy_stream[:7])
                    max_payload_end = len(noisy_stream) - crc.bytes_count
                    payload_end = min(7 + length, max_payload_end)
                    received_chunks.append(noisy_stream[7:payload_end])
                    frame_stored = True
            else:
                nack_by_receiver += 1

            noisy_resp = channel.apply_noise(resp_bytes)

            if (
                crc.verify(noisy_resp)
                and len(noisy_resp) >= 7
                and noisy_resp[0] == Frame.START_FLAG
            ):
                if noisy_resp[3] == FrameType.ACK:
                    valid_acks += 1
                    success = True
                else:
                    total_retrans += 1
            else:
                corrupted_responses += 1
                total_retrans += 1

    reconstructed = b"".join(received_chunks)
    is_ok, diff_bytes = compare_files(original_data, reconstructed)
    bad_share_pct, measured_ber = channel.get_stats()

    return {
        "total_sent": total_sent,
        "retrans": total_retrans,
        "rounds": total_sent,
        "nack_rx": nack_by_receiver,
        "bad_resp": corrupted_responses,
        "valid_acks": valid_acks,
        "efficiency": (len(frames) / total_sent) * 100,
        "is_ok": is_ok,
        "diff_bytes": diff_bytes,
        "bad_share_pct": bad_share_pct,
        "measured_ber": measured_ber,
    }


def run_gbn_ge(frames, original_data, params, crc, window_size=4):
    channel = MonitoredGEChannel(**params)
    receiver = Receiver(crc)

    total_frames = len(frames)
    base = 0
    total_sent = 0
    total_retrans = 0
    rounds = 0
    nack_by_receiver = 0
    corrupted_responses = 0
    valid_acks = 0

    while base < total_frames:
        rounds += 1
        window_end = min(base + window_size, total_frames)
        current_window = frames[base:window_end]

        responses = []
        for frame in current_window:
            total_sent += 1
            raw_stream = frame.build_full_frame(crc)
            noisy_stream = channel.apply_noise(raw_stream)

            resp_bytes = receiver.receive_gbn(noisy_stream)
            if resp_bytes[3] == FrameType.NACK:
                nack_by_receiver += 1

            noisy_resp = channel.apply_noise(resp_bytes)
            responses.append(noisy_resp)

        for noisy_resp in responses:
            if (
                crc.verify(noisy_resp)
                and len(noisy_resp) >= 7
                and noisy_resp[0] == Frame.START_FLAG
            ):
                _, _, _, resp_type, resp_seq, _ = struct.unpack("!BBBBHB", noisy_resp[:7])
                if resp_type == FrameType.ACK:
                    valid_acks += 1
                    if base < resp_seq <= window_end:
                        base = resp_seq
                elif resp_type == FrameType.NACK:
                    confirmed = resp_seq - 1
                    if base < confirmed <= window_end:
                        base = confirmed
            else:
                corrupted_responses += 1

        if base < window_end:
            total_retrans += window_end - base

    reconstructed = b"".join(receiver.received_chunks)
    is_ok, diff_bytes = compare_files(original_data, reconstructed)
    bad_share_pct, measured_ber = channel.get_stats()

    return {
        "total_sent": total_sent,
        "retrans": total_retrans,
        "rounds": rounds,
        "nack_rx": nack_by_receiver,
        "bad_resp": corrupted_responses,
        "valid_acks": valid_acks,
        "efficiency": (total_frames / total_sent) * 100,
        "is_ok": is_ok,
        "diff_bytes": diff_bytes,
        "bad_share_pct": bad_share_pct,
        "measured_ber": measured_ber,
    }


def fmt_pl(val, decimals=2):
    return f"{val:.{decimals}f}".replace(".", ",")


def main():
    data = get_or_create_1mb_file("test_1MB.txt")
    frames = DataFragmenter(chunk_size=255).fragment(data)
    crc = CRCCalculator("CRC-16")

    scenarios = [
        ("G-E 1 (krotkie wiazki)", {"p_good": 0.00001, "p_bad": 0.003, "p_gb": 0.001,    "p_bg": 0.009}),
        ("G-E 2 (srednie wiazki)", {"p_good": 0.00001, "p_bad": 0.003, "p_gb": 0.0001,   "p_bg": 0.0009}),
        ("G-E 3 (dlugie wiazki)",  {"p_good": 0.00001, "p_bad": 0.003, "p_gb": 0.00002,  "p_bg": 0.00018}),
        ("G-E 4 (silna burza)",    {"p_good": 0.00001, "p_bad": 0.05,  "p_gb": 0.000012, "p_bg": 0.002}),
    ]

    csv_filename = "wyniki_ge_1mb.csv"
    print(f"Start testow Gilberta-Elliotta na pliku 1 MB ({len(frames)} ramek, CRC-16)...\n")

    with open(csv_filename, mode="w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f, delimiter=";")
        writer.writerow([
            "Scenariusz",
            "p_G",
            "p_B",
            "P_GB",
            "P_BG",
            "Protokol",
            "Unikalne ramki",
            "Wyslane ramki (razem)",
            "Retransmisje",
            "Liczba rund",
            "Bledy wykryte przez odbiornik (NACK)",
            "Uszkodzone odpowiedzi zwrotne",
            "Poprawne ACK u nadajnika",
            "Efektywnosc (%)",
            "Zmierzony udzial stanu B (%)",
            "Zmierzony BER",
            "Plik zgodny 100%",
            "Rozniace sie bajty",
        ])

        for label, params in scenarios:
            t0 = time.time()
            sw = run_sw_ge(frames, data, params, crc)
            gbn = run_gbn_ge(frames, data, params, crc, window_size=4)
            dt = time.time() - t0

            for name, res in [("Stop-and-Wait", sw), ("Go-Back-N (W=4)", gbn)]:
                print(
                    f"{label:<23} | {name:<15} | wyslano={res['total_sent']:<6} | "
                    f"retrans={res['retrans']:<6} | rundy={res['rounds']:<5} | "
                    f"efekt={res['efficiency']:5.2f}% | stanB={res['bad_share_pct']:5.2f}% | "
                    f"BER={res['measured_ber']:.6f} | OK={'TAK' if res['is_ok'] else 'NIE'}"
                )
                writer.writerow([
                    label,
                    str(params["p_good"]).replace(".", ","),
                    str(params["p_bad"]).replace(".", ","),
                    str(params["p_gb"]).replace(".", ","),
                    str(params["p_bg"]).replace(".", ","),
                    name,
                    len(frames),
                    res["total_sent"],
                    res["retrans"],
                    res["rounds"],
                    res["nack_rx"],
                    res["bad_resp"],
                    res["valid_acks"],
                    fmt_pl(res["efficiency"], 2),
                    fmt_pl(res["bad_share_pct"], 2),
                    fmt_pl(res["measured_ber"], 6),
                    "TAK" if res["is_ok"] else "NIE",
                    res["diff_bytes"],
                ])
            print(f"   (czas obliczen dla {label}: {dt:.1f} s)\n")

    print(f"[GOTOWE] Wyniki zapisano do pliku: {csv_filename}")


if __name__ == "__main__":
    main()