"""El modelo abierto que lee las facturas, corriendo en la placa de esta compu.

Nada sale a internet. Para que rinda, lee varias facturas juntas: la placa tarda casi lo mismo en
escribir una palabra para una que para cuatro. Y nada de lo que diga una factura puede hacerse pasar
por una marca de control del modelo.
"""

from collections.abc import Sequence
from dataclasses import dataclass

from .reader import START


class GpuFull(Exception):
    """Otro programa está usando la placa. No es un problema de la factura."""


@dataclass(frozen=True)
class LocalConfig:
    """Qué modelo y cuánto lugar tiene. Una "ficha" es un pedacito de palabra."""

    model: str = "Qwen/Qwen3.5-4B"  # Apache 2.0
    revision: str = "851bf6e806efd8d0a36b00ddf55e13ccb7b8cd0a"  # siempre la misma versión
    thinking: int = 0  # fichas que puede pensar antes de contestar. Con 0 no piensa
    max_new_tokens: int = 500  # el formulario más largo ocupa menos de la mitad
    max_read: int = 12_000  # una factura más larga que esto la mira una persona
    batch_tokens: int = 16_000  # cuántas fichas entran juntas en la placa
    read_at_once: int = 1024  # lee el papel de a pedazos: usa mucha menos memoria
    free_mb: int = 4500  # con menos memoria libre no arranca: hay otro programa usando la placa

    def __post_init__(self) -> None:
        if self.thinking < 0:
            raise ValueError("thinking tiene que ser 0 o más")
        for name in ("max_new_tokens", "max_read", "batch_tokens", "read_at_once"):
            if getattr(self, name) < 1:
                raise ValueError(f"{name} tiene que ser 1 o más")


# --- Prepararle lo que lee --------------------------------------------------------------------


def disarmed(chat: Sequence[dict], marks: Sequence[str]) -> list[dict]:
    """La charla con las marcas de control ajenas desarmadas: quedan como simple texto.

    El modelo separa quién habla con marcas como `<|im_end|>`. Las reglas ("system") son nuestras y
    no se tocan; la factura y lo que el modelo copió de ella, sí.
    """

    def clean(content: str) -> str:
        while found := next((mark for mark in marks if mark in content), None):
            content = content.replace(found, f"{found[0]} {found[1:]}")
        return content

    return [
        turn if turn["role"] == "system" else turn | {"content": clean(turn["content"])}
        for turn in chat
    ]


def split_too_long(lengths: Sequence[int], limit: int) -> tuple[list[int], list[int]]:
    """Las que se pueden leer y las que no entran, por su lugar en la lista."""
    places = range(len(lengths))
    fits = [place for place in places if lengths[place] <= limit]
    return fits, [place for place in places if lengths[place] > limit]


def in_batches(lengths: Sequence[int], extra: int, limit: int) -> list[list[int]]:
    """Reparte las charlas en tandas que entren en la memoria. Devuelve sus lugares en la lista.

    En una tanda todas ocupan lo que la más larga, así que se juntan las de largo parecido. `extra`
    es el lugar para lo que va a escribir.
    """
    batches: list[list[int]] = []
    for place in sorted(range(len(lengths)), key=lambda place: -lengths[place]):
        longest = lengths[batches[-1][0]] if batches else 0
        if batches and (longest + extra) * (len(batches[-1]) + 1) <= limit:
            batches[-1].append(place)
        else:
            batches.append([place])
    return batches


# --- El modelo --------------------------------------------------------------------------------


class LocalModel:
    """El modelo cargado en la placa, en 4 bits: ocupa la cuarta parte y contesta casi igual."""

    def __init__(self, config: LocalConfig = LocalConfig()):
        import torch
        from transformers import AutoModelForCausalLM, AutoTokenizer, BitsAndBytesConfig

        if not torch.cuda.is_available():
            raise GpuFull("No encuentro la placa NVIDIA: este lector la necesita.")
        free = torch.cuda.mem_get_info()[0] // 2**20
        if free < config.free_mb:
            raise GpuFull(
                f"La placa tiene {free} MB libres y hacen falta {config.free_mb}: cerrá lo que la "
                "esté usando (¿la mesa de ayuda del proyecto anterior?)."
            )
        self.torch, self.config = torch, config
        self.out_of_memory, self.empty_cache = torch.cuda.OutOfMemoryError, torch.cuda.empty_cache
        # Si la memoria no alcanza, que avise. Sin este tope, Windows usa la memoria común y todo se
        # vuelve lentísimo sin dar ningún error.
        torch.cuda.set_per_process_memory_fraction(0.88)
        self.tokenizer = AutoTokenizer.from_pretrained(
            config.model, revision=config.revision, padding_side="left"
        )
        self.model = AutoModelForCausalLM.from_pretrained(
            config.model,
            revision=config.revision,
            dtype=torch.float16,  # la RTX 2060 no tiene bf16
            device_map={"": 0},
            quantization_config=BitsAndBytesConfig(
                load_in_4bit=True,
                bnb_4bit_quant_type="nf4",
                bnb_4bit_use_double_quant=True,
                bnb_4bit_compute_dtype=torch.float16,
            ),
            use_safetensors=True,  # un formato que solo guarda números: no puede traer programas
            use_kernels=False,  # no bajar ni correr código extra de internet
        ).eval()
        self.marks = [mark for mark in self.tokenizer.get_added_vocab() if len(mark) > 1]
        ends = {self.tokenizer.eos_token_id, self.tokenizer.convert_tokens_to_ids("<|im_end|>")}
        self.ends = sorted(end for end in ends if end is not None)
        self.thought_end = self.tokenizer.convert_tokens_to_ids("</think>")
        self.start = "" if config.thinking else START
        self.room = config.max_new_tokens + config.thinking  # lo que puede escribir

    @property
    def peak_mb(self) -> int:
        """Lo máximo que llegó a ocupar en la placa."""
        return self.torch.cuda.max_memory_allocated() // 2**20

    def _sheet(self, chat: list[dict]) -> str:
        """La charla tal como la lee el modelo, con el formulario ya empezado."""
        return (
            self.tokenizer.apply_chat_template(
                disarmed(chat, self.marks),
                tokenize=False,
                add_generation_prompt=True,
                enable_thinking=bool(self.config.thinking),
            )
            + self.start
        )

    def answer(self, chats: Sequence[list[dict]]) -> list[str | None]:
        """Lo que contesta a cada charla, repartidas en tandas. `None` si no entró en la placa."""
        sheets = [self._sheet(chat) for chat in chats]
        ids = self.tokenizer(sheets, add_special_tokens=False)["input_ids"] if sheets else []
        fits, _ = split_too_long([len(row) for row in ids], self.config.max_read)
        answers: list[str | None] = [None] * len(sheets)
        for batch in in_batches([len(ids[i]) for i in fits], self.room, self.config.batch_tokens):
            places = [fits[i] for i in batch]
            for place, written in zip(
                places, self._write([sheets[i] for i in places]), strict=True
            ):
                answers[place] = written
        return answers

    def _write(self, sheets: list[str]) -> list[str]:
        """Lo que escribe para cada una de la tanda. Si no entran juntas, prueba con la mitad.

        Las larguísimas ya quedaron afuera: si no entra ni una sola, la placa la tomó otro programa.
        Se corta ahí, porque anotar "sin lectura" sería culpar a la factura.
        """
        try:
            return self._generate(sheets)
        except self.out_of_memory:
            pass  # se sale del `except` antes de reintentar: el error retiene memoria
        self.empty_cache()
        if len(sheets) == 1:
            raise GpuFull("La placa se quedó sin memoria con una sola factura: cerrá lo demás.")
        half = len(sheets) // 2
        return self._write(sheets[:half]) + self._write(sheets[half:])

    def _generate(self, sheets: list[str]) -> list[str]:
        inputs = self.tokenizer(
            sheets, return_tensors="pt", padding=True, add_special_tokens=False
        ).to(0)
        width = inputs["input_ids"].shape[1]

        def stop_thinking(ids, scores):
            """Cuando se le acaba el lugar para pensar, la única ficha posible es "terminé"."""
            if ids.shape[1] - width == self.config.thinking:
                for row in range(len(sheets)):
                    if self.thought_end not in ids[row, width:]:
                        scores[row] = -float("inf")
                        scores[row, self.thought_end] = 0
            return scores

        with self.torch.inference_mode():
            output = self.model.generate(
                **inputs,
                max_new_tokens=self.room,
                do_sample=False,  # sin azar: siempre la ficha más probable
                temperature=None,
                top_p=None,
                top_k=None,
                eos_token_id=self.ends,
                pad_token_id=self.tokenizer.pad_token_id,
                prefill_chunk_size=self.config.read_at_once,
                logits_processor=[stop_thinking] if self.config.thinking else None,
            )
        rows = output[:, width:].tolist()
        return [self.start + self.tokenizer.decode(self._until_the_end(row)) for row in rows]

    def _until_the_end(self, row: list[int]) -> list[int]:
        return row[: next((place for place, one in enumerate(row) if one in self.ends), len(row))]
