import pytest

from pipeline.spelling import alike, has_remark, in_script, plain, same_sound, sound


@pytest.mark.parametrize(
    "one, other",
    [
        ("Bādāmi", "Badami"),
        ("Tiruvalam", "Thiruvalam"),
        ("Waris Aliganj", "Warisaliganj"),
        ("Bhīlwāra", "Bhilwara"),
        ("Kozhikode", "Kolikode"),
        ("Calicut", "Kalikut"),
    ],
)
def test_two_ways_to_write_one_sound_are_equal(one, other):
    assert sound(one) == sound(other)


@pytest.mark.parametrize(
    "one, other",
    [("Hosapete", "Hospet"), ("Perumpavur", "Perumbavoor"), ("Hungund", "Hunagund"), ("Vijayawada", "Vijaywada")],
)
def test_spellings_of_one_town_are_alike(one, other):
    assert alike(one, other) >= 0.85


@pytest.mark.parametrize(
    "one, other", [("Rampur", "Rajpur"), ("Sirsi", "Sirsa"), ("Kalyan", "Kalol"), ("Bengaluru", "Mangaluru")]
)
def test_other_towns_are_not_alike(one, other):
    assert alike(one, other) < 0.85


def test_a_name_without_letters_is_like_nothing():
    assert alike("", "") == alike("123", "123") == 0


def test_plain_letters_only():
    assert plain("Tiruchchirāppalli") == "Tiruchchirappalli"
    assert plain("Port Blair") == "Port Blair"
    assert plain("Survepalle Bit ? II") == "Survepalle Bit II"  # a dash that got lost
    assert plain("होसपेट") == ""


def test_a_name_must_be_in_its_own_script_and_without_remarks():
    assert in_script("ಹೊಸಪೇಟೆ", "kannada") == "ಹೊಸಪೇಟೆ"
    assert in_script(" नई  दिल्ली ", "hindi") == "नई दिल्ली"
    assert in_script("ಯ.ನಾ.ಹೊಸಕೋಟೆ", "kannada") == "ಯ.ನಾ.ಹೊಸಕೋಟೆ"
    for wrong in ("होसपेट", "Hosapete", "ಹೊಸಪೇಟೆ (ನಗರ)", "ಬಳ್ಳಾರಿ ಜಿಲ್ಲೆ", ", ಕರ್ನಾಟಕ", "", None):
        assert in_script(wrong, "kannada") == ""
    for wrong in ("दुमका ज़िला", "दुमका जिला", "ಹೊಸಪೇಟೆ", "दुमका 814101"):
        assert in_script(wrong, "hindi") == ""


def test_a_letter_with_a_dot_is_always_written_in_the_same_way():
    assert in_script("\u092b\u093e\u095b\u093f\u0932", "hindi") == in_script("\u092b\u093e\u091c\u093c\u093f\u0932", "hindi")


def test_the_word_for_a_district_inside_a_name_is_part_of_the_name():
    for name in ("डार्जिलिंग", "फाजिल्का", "मण्डलेश्वर"):
        assert in_script(name, "hindi") == name


def test_the_district_behind_a_comma_is_cut_off():
    assert in_script("मद्दूर, मांडया", "hindi") == "मद्दूर"
    assert in_script("Maddur, मांडया", "hindi") == ""


@pytest.mark.parametrize(
    "name, spellings",
    [
        ("ಹೊಸಪೇಟೆ", ["Hosapete"]),
        ("ಬಳ್ಳಾರಿ", ["Ballari"]),
        ("दिल्ली", ["Delhi"]),
        ("अयोध्या", ["Ayodhya"]),
        ("छत्तीसगढ़", ["Chhattisgarh"]),
        ("ಚಿತ್ರದುರ್ಗ", ["Chitradurga"]),
        ("ದಾಂಡೇಲಿ", ["Dandeli"]),
        ("तूतीकोरिन", ["Thoothukudi", "Tuticorin"]),
        ("मऊ", ["Mau"]),
        ("बाढ़", ["Barh"]),
        ("बजबज", ["Budge Budge"]),
        ("ಕಂಕೋಲಿಂ", ["Cuncolim"]),
    ],
)
def test_a_name_in_an_indian_script_sounds_like_its_town(name, spellings):
    assert same_sound(name, spellings)


@pytest.mark.parametrize("name, spellings", [("ರಾಯಚೂರು", ["Hosapete", "Hospet"]), ("कर्नाटक", ["Bengaluru"])])
def test_the_name_of_something_else_is_noticed(name, spellings):
    assert not same_sound(name, spellings)


@pytest.mark.parametrize(
    "name, spelling",
    [
        ("साँची का स्तूप", "Sanchi"),
        ("फकिराग्राम जंक्शन रेलवे स्टेशन", "Fakiragram"),
        ("रोहट किला", "Rohat"),
        ("ಪುಲ್ವಾಮಾ ತೆಹಸೀಲ್", "Pulwama"),
        ("ಮಹಾಬಲಿಪುರಂನ ಸ್ಮಾರಕಗಳ ಸಮೂಹ", "Mahabalipuram"),
        ("ಸಿರ್ಸಿ ಸಿದ್ದಾಪುರ", "Siddapura"),
        ("लखीमपुर-खीरी", "Lakhimpur"),
    ],
)
def test_a_name_that_fits_better_without_some_of_its_words_means_something_else(name, spelling):
    assert has_remark(name, spelling, [spelling, "Somewhere"])


@pytest.mark.parametrize(
    "name, spelling",
    [
        ("ಖರಗ್ ಪುರ", "Kharagpur"),
        ("ಕಲ್ಯಾಣ ದುರ್ಗ", "Kalyandurgam"),
        ("मंदिर हसौद", "Mandir Hasaud"),
        ("अटल नगर-नवा रायपुर", "Atal Nagar-Nava Raipur"),
        ("ಯ.ನಾ.ಹೊಸಕೋಟೆ", "Y.N. Hosakote"),
        ("ಹೊಸಪೇಟೆ", "Hosapete"),
    ],
)
def test_a_name_in_more_words_than_in_english_is_still_the_name(name, spelling):
    assert not has_remark(name, spelling, [spelling, "Somewhere"])


def test_a_name_with_a_translated_word_is_still_the_name():
    assert not has_remark("नई टिहरी", "New Tehri", ["New Tehri", "Tehri"])
    assert not has_remark("कल्याण-डोंबिवली", "Kalyan-Dombivli", ["Kalyan-Dombivli", "Kalyan"])
