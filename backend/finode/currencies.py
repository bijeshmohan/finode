"""The currencies a person can choose (ISO 4217): code, name, decimals and the sign people write.

The whole ledger is kept in one currency, chosen in Settings; INR until changed.
"""

from dataclasses import dataclass

DEFAULT_CURRENCY = "INR"


@dataclass(frozen=True)
class Currency:
    code: str
    name: str
    decimals: int
    symbol: str | None = None


CURRENCIES: dict[str, Currency] = {
    c.code: c
    for c in (
        Currency("AED", "UAE Dirham", 2, None),
        Currency("AFN", "Afghan Afghani", 2, None),
        Currency("ALL", "Albanian Lek", 2, None),
        Currency("AMD", "Armenian Dram", 2, None),
        Currency("AOA", "Angolan Kwanza", 2, None),
        Currency("ARS", "Argentine Peso", 2, None),
        Currency("AUD", "Australian Dollar", 2, "A$"),
        Currency("AWG", "Aruban Florin", 2, None),
        Currency("AZN", "Azerbaijani Manat", 2, None),
        Currency("BAM", "Bosnia-Herzegovina Convertible Mark", 2, None),
        Currency("BBD", "Barbadian Dollar", 2, None),
        Currency("BDT", "Bangladeshi Taka", 2, None),
        Currency("BHD", "Bahraini Dinar", 3, None),
        Currency("BIF", "Burundian Franc", 0, None),
        Currency("BMD", "Bermudian Dollar", 2, None),
        Currency("BND", "Brunei Dollar", 2, None),
        Currency("BOB", "Bolivian Boliviano", 2, None),
        Currency("BRL", "Brazilian Real", 2, "R$"),
        Currency("BSD", "Bahamian Dollar", 2, None),
        Currency("BTN", "Bhutanese Ngultrum", 2, None),
        Currency("BWP", "Botswana Pula", 2, None),
        Currency("BYN", "Belarusian Ruble", 2, None),
        Currency("BZD", "Belize Dollar", 2, None),
        Currency("CAD", "Canadian Dollar", 2, "C$"),
        Currency("CDF", "Congolese Franc", 2, None),
        Currency("CHF", "Swiss Franc", 2, None),
        Currency("CLP", "Chilean Peso", 0, None),
        Currency("CNY", "Chinese Yuan", 2, "CN¥"),
        Currency("COP", "Colombian Peso", 2, None),
        Currency("CRC", "Costa Rican Colon", 2, None),
        Currency("CUP", "Cuban Peso", 2, None),
        Currency("CVE", "Cape Verdean Escudo", 2, None),
        Currency("CZK", "Czech Koruna", 2, None),
        Currency("DJF", "Djiboutian Franc", 0, None),
        Currency("DKK", "Danish Krone", 2, None),
        Currency("DOP", "Dominican Peso", 2, None),
        Currency("DZD", "Algerian Dinar", 2, None),
        Currency("EGP", "Egyptian Pound", 2, None),
        Currency("ERN", "Eritrean Nakfa", 2, None),
        Currency("ETB", "Ethiopian Birr", 2, None),
        Currency("EUR", "Euro", 2, "€"),
        Currency("FJD", "Fijian Dollar", 2, None),
        Currency("FKP", "Falkland Islands Pound", 2, None),
        Currency("GBP", "Pound Sterling", 2, "£"),
        Currency("GEL", "Georgian Lari", 2, None),
        Currency("GHS", "Ghanaian Cedi", 2, None),
        Currency("GIP", "Gibraltar Pound", 2, None),
        Currency("GMD", "Gambian Dalasi", 2, None),
        Currency("GNF", "Guinean Franc", 0, None),
        Currency("GTQ", "Guatemalan Quetzal", 2, None),
        Currency("GYD", "Guyanese Dollar", 2, None),
        Currency("HKD", "Hong Kong Dollar", 2, "HK$"),
        Currency("HNL", "Honduran Lempira", 2, None),
        Currency("HTG", "Haitian Gourde", 2, None),
        Currency("HUF", "Hungarian Forint", 2, None),
        Currency("IDR", "Indonesian Rupiah", 2, None),
        Currency("ILS", "Israeli New Shekel", 2, None),
        Currency("INR", "Indian Rupee", 2, "₹"),
        Currency("IQD", "Iraqi Dinar", 3, None),
        Currency("IRR", "Iranian Rial", 2, None),
        Currency("ISK", "Icelandic Krona", 0, None),
        Currency("JMD", "Jamaican Dollar", 2, None),
        Currency("JOD", "Jordanian Dinar", 3, None),
        Currency("JPY", "Japanese Yen", 0, "¥"),
        Currency("KES", "Kenyan Shilling", 2, None),
        Currency("KGS", "Kyrgyzstani Som", 2, None),
        Currency("KHR", "Cambodian Riel", 2, None),
        Currency("KMF", "Comorian Franc", 0, None),
        Currency("KPW", "North Korean Won", 2, None),
        Currency("KRW", "South Korean Won", 0, None),
        Currency("KWD", "Kuwaiti Dinar", 3, None),
        Currency("KYD", "Cayman Islands Dollar", 2, None),
        Currency("KZT", "Kazakhstani Tenge", 2, None),
        Currency("LAK", "Lao Kip", 2, None),
        Currency("LBP", "Lebanese Pound", 2, None),
        Currency("LKR", "Sri Lankan Rupee", 2, None),
        Currency("LRD", "Liberian Dollar", 2, None),
        Currency("LSL", "Lesotho Loti", 2, None),
        Currency("LYD", "Libyan Dinar", 3, None),
        Currency("MAD", "Moroccan Dirham", 2, None),
        Currency("MDL", "Moldovan Leu", 2, None),
        Currency("MGA", "Malagasy Ariary", 2, None),
        Currency("MKD", "Macedonian Denar", 2, None),
        Currency("MMK", "Myanmar Kyat", 2, None),
        Currency("MNT", "Mongolian Tugrik", 2, None),
        Currency("MOP", "Macanese Pataca", 2, None),
        Currency("MRU", "Mauritanian Ouguiya", 2, None),
        Currency("MUR", "Mauritian Rupee", 2, None),
        Currency("MVR", "Maldivian Rufiyaa", 2, None),
        Currency("MWK", "Malawian Kwacha", 2, None),
        Currency("MXN", "Mexican Peso", 2, None),
        Currency("MYR", "Malaysian Ringgit", 2, None),
        Currency("MZN", "Mozambican Metical", 2, None),
        Currency("NAD", "Namibian Dollar", 2, None),
        Currency("NGN", "Nigerian Naira", 2, None),
        Currency("NIO", "Nicaraguan Cordoba", 2, None),
        Currency("NOK", "Norwegian Krone", 2, None),
        Currency("NPR", "Nepalese Rupee", 2, None),
        Currency("NZD", "New Zealand Dollar", 2, "NZ$"),
        Currency("OMR", "Omani Rial", 3, None),
        Currency("PAB", "Panamanian Balboa", 2, None),
        Currency("PEN", "Peruvian Sol", 2, None),
        Currency("PGK", "Papua New Guinean Kina", 2, None),
        Currency("PHP", "Philippine Peso", 2, None),
        Currency("PKR", "Pakistani Rupee", 2, None),
        Currency("PLN", "Polish Zloty", 2, None),
        Currency("PYG", "Paraguayan Guarani", 0, None),
        Currency("QAR", "Qatari Riyal", 2, None),
        Currency("RON", "Romanian Leu", 2, None),
        Currency("RSD", "Serbian Dinar", 2, None),
        Currency("RUB", "Russian Ruble", 2, None),
        Currency("RWF", "Rwandan Franc", 0, None),
        Currency("SAR", "Saudi Riyal", 2, None),
        Currency("SBD", "Solomon Islands Dollar", 2, None),
        Currency("SCR", "Seychellois Rupee", 2, None),
        Currency("SDG", "Sudanese Pound", 2, None),
        Currency("SEK", "Swedish Krona", 2, None),
        Currency("SGD", "Singapore Dollar", 2, "S$"),
        Currency("SHP", "Saint Helena Pound", 2, None),
        Currency("SLE", "Sierra Leonean Leone", 2, None),
        Currency("SOS", "Somali Shilling", 2, None),
        Currency("SRD", "Surinamese Dollar", 2, None),
        Currency("SSP", "South Sudanese Pound", 2, None),
        Currency("STN", "Sao Tome and Principe Dobra", 2, None),
        Currency("SVC", "Salvadoran Colon", 2, None),
        Currency("SYP", "Syrian Pound", 2, None),
        Currency("SZL", "Swazi Lilangeni", 2, None),
        Currency("THB", "Thai Baht", 2, None),
        Currency("TJS", "Tajikistani Somoni", 2, None),
        Currency("TMT", "Turkmenistani Manat", 2, None),
        Currency("TND", "Tunisian Dinar", 3, None),
        Currency("TOP", "Tongan Paanga", 2, None),
        Currency("TRY", "Turkish Lira", 2, None),
        Currency("TTD", "Trinidad and Tobago Dollar", 2, None),
        Currency("TWD", "New Taiwan Dollar", 2, None),
        Currency("TZS", "Tanzanian Shilling", 2, None),
        Currency("UAH", "Ukrainian Hryvnia", 2, None),
        Currency("UGX", "Ugandan Shilling", 0, None),
        Currency("USD", "US Dollar", 2, "$"),
        Currency("UYU", "Uruguayan Peso", 2, None),
        Currency("UZS", "Uzbekistani Som", 2, None),
        Currency("VES", "Venezuelan Bolivar", 2, None),
        Currency("VND", "Vietnamese Dong", 0, None),
        Currency("VUV", "Vanuatu Vatu", 0, None),
        Currency("WST", "Samoan Tala", 2, None),
        Currency("XAF", "Central African CFA Franc", 0, None),
        Currency("XCD", "East Caribbean Dollar", 2, None),
        Currency("XCG", "Caribbean Guilder", 2, None),
        Currency("XOF", "West African CFA Franc", 0, None),
        Currency("XPF", "CFP Franc", 0, None),
        Currency("YER", "Yemeni Rial", 2, None),
        Currency("ZAR", "South African Rand", 2, None),
        Currency("ZMW", "Zambian Kwacha", 2, None),
        Currency("ZWG", "Zimbabwe Gold", 2, None),
    )
}

# Withdrawn from ISO 4217: no longer offered, but books kept in one stay in it.
RETIRED: dict[str, Currency] = {
    c.code: c
    for c in (
        Currency("ANG", "Netherlands Antillean Guilder", 2, None),  # 2025, for the Caribbean guilder
        Currency("BGN", "Bulgarian Lev", 2, None),  # 2026, for the euro
    )
}


def find(code: str | None) -> Currency | None:
    code = (code or "").strip().upper()
    return CURRENCIES.get(code) or RETIRED.get(code)


def offered(current: str | None) -> list[Currency]:
    """What a person can choose, and what they have, when that is no longer offered."""
    retired = RETIRED.get(current or "")
    return [*CURRENCIES.values(), *([retired] if retired else [])]
