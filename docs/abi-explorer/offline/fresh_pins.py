"""Explicit allowlist of private, independently verified study copies."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Pin:
    name: str
    revision: str
    issuance_sha256: str
    ledger_sha256: str
    bank: str
    evidence: str
    order: str
    program: str
    issued: int
    positions: int
    refs: int
    decisions: int
    inline_decisions: bool = True


# Each key is the exact basename of an isolated two-file copy. Never infer a pin
# from issuance.json or the replay catalog.
PINS = {
    "unified-fresh-f9KaMRlSnIwx": Pin(
        name="Fresh-EggCC",
        revision="fdea387f63039a0df906207687b8d80415b58fa5",
        issuance_sha256="130839739e435c46f043975c5a73308dad8f1c13a4190d4e0ab47adbeb5c5b99",
        ledger_sha256="83226154d4770880292afcde0bd706c5d61342b25579ec58e24b1c9da63de883",
        bank="a5db9d64eddd9983728255069a5b1b18f91015d5a426f28889a767bcb0a74709",
        evidence="54f77830e4d37f6c551b8175f64857b1f23631fecc80cc946fe4f080857a11d1",
        order="805d2ba6cfc9da412af08949fe4105f1fb2714039f04b25326dae5bbc8bdf2e8",
        program="d1423790c896fd40f6df577f4d79710721fde6954afba60989512a3a58bf38b6",
        issued=18,
        positions=196,
        refs=26,
        decisions=24,
        inline_decisions=False,
    ),
    "unified-fresh-guSU7pVZVuSm": Pin(
        name="Fresh-Feeders",
        revision="1c482af17526470905bd4ec75319540b90e11d27",
        issuance_sha256="d0518c7c1b32d07f1b1081c7aa3d78f9b1bf51846c1dc04a802379ffaa333272",
        ledger_sha256="1a0e0366eafb94e99d60d18626bb6f7e86f0960cf3811f86c1066a49f486d02c",
        bank="041d17687536a7e76cf5f870a1ed92485ca09c8135e7a9ed042d9127930452a4",
        evidence="ed8f0c8bb24b8d5924dd16b928aa1a3fe298e77a0519f76d9b76757dbf539bf9",
        order="3774491a3ee5a0e67fd712a750ba8061b47c2a15d80da544dd6d2a6ba484604a",
        program="d1423790c896fd40f6df577f4d79710721fde6954afba60989512a3a58bf38b6",
        issued=16,
        positions=97,
        refs=34,
        decisions=24,
    ),
    "unified-fresh-OTFiPqSDXGC3": Pin(
        name="Fresh-Visible",
        revision="08abbe55ce140816d37930da377d1d01786098a5",
        issuance_sha256="ad38a88a575928583daf4a7cf27a7ae8743fb38896660ba8ebb8ad75e99d471b",
        ledger_sha256="8d09a2d4e0dc57867ff79fdd14a0025c81d7c97094138d11adf1df2bfdada25d",
        bank="6da5580c6d0fe517b9080031007882c30abdb1ae20ef983c83662fb7b01561f0",
        evidence="de693febe084a3c6f2786dfb4a187b4cda565be5bad126decdf328ee64e9092a",
        order="720202755835f474e3c0a2ee2a54536c1449443b0b41ec89937411c11483731d",
        program="d1423790c896fd40f6df577f4d79710721fde6954afba60989512a3a58bf38b6",
        issued=18,
        positions=129,
        refs=42,
        decisions=24,
    ),
    "unified-fresh-01jBYrZcbadE": Pin(
        name="Fresh-Distinct",
        revision="08abbe55ce140816d37930da377d1d01786098a5",
        issuance_sha256="614c466fc766238602595e8a4cd01b9875643a931263cbb21b219f6297fb8a53",
        ledger_sha256="a827d340dc4aaf747df0e8a896a61d2c7f97f606be4d7082ea0c9a23231b81d0",
        bank="fa4e16dc899cca4ee09ebf7b745bcee04567550c57d095351debdb0d3cbfd6a7",
        evidence="92cb3acc142d0ec5746469ed17864e6ca87bda27c8065d810ccaedc8fb83a374",
        order="9ebb980072770a331775a5cad2b37167e0bd836455bc0628dc55e649155481ea",
        program="d1423790c896fd40f6df577f4d79710721fde6954afba60989512a3a58bf38b6",
        issued=21,
        positions=157,
        refs=45,
        decisions=24,
    ),
    "unified-fresh-d77Ntvcj7xBi": Pin(
        name="Fresh-Wave",
        revision="cb7ad92c40db2b464adbbdcf85b68bc4f76647f3",
        issuance_sha256="52e659e143157d31d1309e369cce8a0cf95125bc6ffb9015d7b75ec49b5f9a5c",
        ledger_sha256="0e4b958683a50b692b3ed965f163204065235074c19384c7f557a2e8dde3c77a",
        bank="33f4ab8358523c0fcb15b5f16858fd64e77f48e941d8ac66be0aaa892838276f",
        evidence="2b1ea97c6a5b35da8049e9afd396cb88e42a623823ae1f9ad4666b2e5a62bf41",
        order="04cefb64f8cbbaa5e34a59a89d8d8e254ee20835c5baceeed86d59ff769d6521",
        program="d1423790c896fd40f6df577f4d79710721fde6954afba60989512a3a58bf38b6",
        issued=12,
        positions=81,
        refs=29,
        decisions=12,
    ),
    "unified-fresh-iijPrCTg7Fyz": Pin(
        name="Fresh-Novel",
        revision="17b9e6583c46a9f9df517374823da4ab13899498",
        issuance_sha256="26e0782fee4962710567401be58babd74d8ea8c7ef56d0a13c92351bf4176ef4",
        ledger_sha256="016b10561404c6e4c952f1306ccafa69f7f04efce456f80ffb4a287203ef1997",
        bank="ff430825e268453f93dbdbab82996e1c5e113ca389b98cbdaedfc7dd716f2c7b",
        evidence="fd166ebe356ca5403bf473eb2f92c023cd78c4026de4d433f20f51042df35d2c",
        order="ebed2e48f0bd40845d81c35d3c79d505c4ddd3f0963e670294e2dafdfbfbb981",
        program="d1423790c896fd40f6df577f4d79710721fde6954afba60989512a3a58bf38b6",
        issued=21,
        positions=137,
        refs=45,
        decisions=24,
    ),
    "unified-fresh-mmS1xLGsDvJS": Pin(
        name="Fresh-Shared",
        revision="3ed2bc04a39a9c28c919a460ddfed7e8fcfd9ba0",
        issuance_sha256="36f13a5823823d46031f20e69df97b7db33d6dbaca76af3b06abf346fa6b7673",
        ledger_sha256="62363b4a0cb16539257e1bb038683dce826b0b8342523745a0f0c3bae2264d75",
        bank="e4e0d35c1ed7592537b7be7db769ec21313e417fbd0387a6061360bb823f6494",
        evidence="2c5a53fc18e65e0db01e64faee5e0cb2b43c957111da54e6fe497f0fd68cc5af",
        order="f6e9a64d77ac8e0394c710e7d032464d65a22f54ff268f997340da7be1072306",
        program="d1423790c896fd40f6df577f4d79710721fde6954afba60989512a3a58bf38b6",
        issued=12,
        positions=59,
        refs=29,
        decisions=12,
    ),
    "unified-fresh-5HD8qaAPyaGv": Pin(
        name="Fresh-Relations",
        revision="12798d328ecafe57d707f33468b028bf800698ac",
        issuance_sha256="cdc0ff76efa991d3c4e6c71b68f0a0e5f57cafe9c01cb4189752d3a6d7fc0e58",
        ledger_sha256="d255c22217b6926d190c012244614af6c644a992b4ff6efa51f2c6a7b767aae6",
        bank="22c0bb44a2c9b69f20be7fcb86f0f0aba453b10030b3f23cee71313ee3b69362",
        evidence="754acce04ed6e6508566d170c957825cb4b3e4b0ad3adfb499054dd1bfc65a7b",
        order="daddf23c0c8e5fd0aec97eea2fccc355bc4578fb3b87a48f13bcfabb9944f070",
        program="d1423790c896fd40f6df577f4d79710721fde6954afba60989512a3a58bf38b6",
        issued=12,
        positions=92,
        refs=24,
        decisions=12,
    ),
}
