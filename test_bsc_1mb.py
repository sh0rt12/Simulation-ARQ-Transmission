#test_bsc_1mb.py

import csv
import os
import struct
import time
from src.channel import Channel, ChannelModel
from src.coding import CRCCalculator
from src.frame import DataFragmenter, Frame, FrameType
from src.receiver import Receiver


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


def run_sw_bsc(frames, original_data, p, crc):
    channel = Channel(model=ChannelModel.BSC, p=p)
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

            # Zliczanie decyzji odbiornika (przed zaszumieniem kanału zwrotnego)
            if resp_bytes[3] == FrameType.ACK:
                if not frame_stored and len(noisy_stream) >= 7:
                    _, _, _, _, _, length = struct.unpack("!BBBBHB", noisy_stream[:7])
                    max_payload_end = len(noisy_stream) - crc.bytes_count
                    payload_end = min(7 + length, max_payload_end)
                    received_chunks.append(noisy_stream[7:payload_end])
                    frame_stored = True
            else:
                nack_by_receiver += 1

            # Kanał zwrotny (odpowiedź ACK/NACK)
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
    }


def run_gbn_bsc(frames, original_data, p, crc, window_size=4):
    channel = Channel(model=ChannelModel.BSC, p=p)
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
                    # Akceptujemy przesunięcie okna tylko w granicach bieżącej serii
                    if base < resp_seq <= window_end:
                        base = resp_seq
            else:
                corrupted_responses += 1

        if base < window_end:
            total_retrans += (window_end - base)

    reconstructed = b"".join(receiver.received_chunks)
    is_ok, diff_bytes = compare_files(original_data, reconstructed)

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
    }


def fmt_pl(val, decimals=2):
    return str(round(val, decimals)).replace(".", ",")


def main():
    data = get_or_create_1mb_file("test_1MB.txt")
    frames = DataFragmenter(chunk_size=255).fragment(data)

    # 4 progi dla optymalnego CRC-16 + 1 test porównawczy z CRC-4
    scenarios = [
        (0.00001, "CRC-16"),
        (0.0001, "CRC-16"),
        (0.0003, "CRC-16"),
        (0.0005, "CRC-16"),
        (0.0005, "CRC-4"),
    ]

    csv_filename = "wyniki_bsc_1mb.csv"

    print(f"Start testow BSC na pliku 1 MB ({len(frames)} ramek)...\n")

    with open(csv_filename, mode="w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f, delimiter=";")
        writer.writerow([
            "p (BSC)",
            "Typ CRC",
            "Protokol",
            "Unikalne ramki",
            "Wyslane ramki (razem)",
            "Retransmisje",
            "Liczba rund",
            "Bledy wykryte przez odbiornik (NACK)",
            "Uszkodzone odpowiedzi zwrotne",
            "Poprawne ACK u nadajnika",
            "Efektywnosc (%)",
            "Plik zgodny 100%",
            "Rozniace sie bajty",
        ])

        for p, crc_name in scenarios:
            crc = CRCCalculator(crc_name)
            t0 = time.time()
            sw = run_sw_bsc(frames, data, p, crc)
            gbn = run_gbn_bsc(frames, data, p, crc, window_size=4)
            dt = time.time() - t0

            for name, res in [("Stop-and-Wait", sw), ("Go-Back-N (W=4)", gbn)]:
                print(
                    f"p={p:<7} | {crc_name:<6} | {name:<15} | wyslano={res['total_sent']:<6} | "
                    f"retrans={res['retrans']:<6} | NACK={res['nack_rx']:<6} | "
                    f"zly_zwrot={res['bad_resp']:<4} | efekt={res['efficiency']:5.1f}% | "
                    f"OK={'TAK' if res['is_ok'] else 'NIE'} (roznice: {res['diff_bytes']} B)"
                )
                writer.writerow([
                    str(p).replace(".", ","),
                    crc_name,
                    name,
                    len(frames),
                    res["total_sent"],
                    res["retrans"],
                    res["rounds"],
                    res["nack_rx"],
                    res["bad_resp"],
                    res["valid_acks"],
                    fmt_pl(res["efficiency"], 2),
                    "TAK" if res["is_ok"] else "NIE",
                    res["diff_bytes"],
                ])
            print(f"   (czas obliczen dla p={p}, {crc_name}: {dt:.1f} s)\n")

    print(f"[GOTOWE] Wyniki zapisano do pliku: {csv_filename}")


if __name__ == "__main__":
    main()