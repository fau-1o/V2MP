"""Unit tests for v2mp.xmp."""

from __future__ import annotations

import pytest

from v2mp.config import NS_CONTAINER, NS_CONTAINER_ITEM, NS_GCAMERA
from v2mp.xmp import (
    build_motion_photo_xmp,
    has_container_item_element,
    has_legacy_microvideo_tags,
    has_motion_photo_flag,
    parse_video_length_from_xmp,
    required_namespaces_present,
)


def test_build_motion_photo_xmp_contains_namespaces() -> None:
    xmp = build_motion_photo_xmp(video_length_bytes=12345, primary_length=99999)
    assert NS_GCAMERA.encode() in xmp
    assert NS_CONTAINER.encode() in xmp
    assert NS_CONTAINER_ITEM.encode() in xmp


def test_build_motion_photo_xmp_namespace_placement_matches_real_sample() -> None:
    """
    Regression test: a full-body hex dump of a genuine sample confirms
    ``xmlns:GCamera``/``xmlns:Container``/``xmlns:Item`` are declared on
    ``<rdf:Description>`` itself, NOT hoisted onto the root
    ``<x:xmpmeta>`` element (which is XML-equivalent but not what the
    real device writes).
    """
    xmp = build_motion_photo_xmp(video_length_bytes=20612938, primary_length=1027098)

    # The namespace declarations must appear on rdf:Description...
    description_start = xmp.find(b"<rdf:Description")
    description_end = xmp.find(b">", description_start)
    description_tag = xmp[description_start:description_end]
    assert b'xmlns:GCamera="' + NS_GCAMERA.encode() + b'"' in description_tag
    assert b'xmlns:Container="' + NS_CONTAINER.encode() + b'"' in description_tag
    assert b'xmlns:Item="' + NS_CONTAINER_ITEM.encode() + b'"' in description_tag

    # ...and must NOT appear on the root x:xmpmeta element.
    xmpmeta_start = xmp.find(b"<x:xmpmeta")
    xmpmeta_end = xmp.find(b">", xmpmeta_start)
    xmpmeta_tag = xmp[xmpmeta_start:xmpmeta_end]
    assert b"xmlns:GCamera" not in xmpmeta_tag
    assert b"xmlns:Container" not in xmpmeta_tag
    assert b"xmlns:Item" not in xmpmeta_tag


def test_build_motion_photo_xmp_rejects_non_positive_length() -> None:
    with pytest.raises(ValueError):
        build_motion_photo_xmp(video_length_bytes=0, primary_length=100)
    with pytest.raises(ValueError):
        build_motion_photo_xmp(video_length_bytes=-5, primary_length=100)


def test_build_motion_photo_xmp_requires_primary_length() -> None:
    """
    Regression test: primary_length has no safe default (unlike
    primary_padding) since a wrong/placeholder value would be actively
    misleading rather than merely absent -- see the confirmed formula in
    the module docstring.
    """
    with pytest.raises(ValueError):
        build_motion_photo_xmp(video_length_bytes=100)


def test_parse_video_length_from_xmp_round_trip() -> None:
    xmp = build_motion_photo_xmp(video_length_bytes=987654, primary_length=555555)
    assert parse_video_length_from_xmp(xmp) == 987654


def test_has_motion_photo_flag_true_for_generated_xmp() -> None:
    xmp = build_motion_photo_xmp(video_length_bytes=100, primary_length=1000)
    assert has_motion_photo_flag(xmp) is True


def test_has_motion_photo_flag_false_for_unrelated_xml() -> None:
    assert has_motion_photo_flag(b"<x:xmpmeta><rdf:RDF></rdf:RDF></x:xmpmeta>") is False


def test_required_namespaces_present() -> None:
    xmp = build_motion_photo_xmp(video_length_bytes=100, primary_length=1000)
    assert required_namespaces_present(xmp) is True
    assert required_namespaces_present(b"no namespaces here") is False


def test_presentation_timestamp_written() -> None:
    xmp = build_motion_photo_xmp(
        video_length_bytes=100, presentation_timestamp_us=42000, primary_length=1000
    )
    assert b"42000" in xmp


def test_container_item_is_element_not_item_item() -> None:
    """
    Regression test for the Container:Item vs Item:Item structural bug.

    Google/Xiaomi gallery apps require the container entries to be
    <Container:Item> elements (element in the Container namespace,
    attributes in the Item namespace) -- NOT <Item:Item> elements. Both
    are XML-well-formed, but only the former is recognized by strict
    gallery-app XMP walkers.
    """
    xmp = build_motion_photo_xmp(video_length_bytes=100, primary_length=1000)
    assert has_container_item_element(xmp) is True
    # The element opening tag must literally read "Container:Item".
    assert b"<Container:Item" in xmp
    assert b"<Item:Item" not in xmp


def test_xmptk_and_parse_type_resource_present() -> None:
    xmp = build_motion_photo_xmp(video_length_bytes=100, primary_length=1000)
    assert b'x:xmptk="Adobe XMP Core 5.1.0-jc003"' in xmp
    assert b'rdf:parseType="Resource"' in xmp


def test_no_xpacket_wrapper() -> None:
    """
    Regression test: a byte-level diff against a genuine sample showed the
    real XMP packet starts directly with <x:xmpmeta -- no <?xpacket?>
    processing-instruction wrapper. An earlier version of this function
    added that wrapper.
    """
    xmp = build_motion_photo_xmp(video_length_bytes=100, primary_length=1000)
    assert xmp.startswith(b"<x:xmpmeta")
    assert b"<?xpacket" not in xmp


def test_primary_item_length_and_padding_match_confirmed_whatsapp_sample() -> None:
    """
    Regression test: TWO independent genuine WhatsApp-relayed Motion
    Photo samples (one iPhone-origin, one Xiaomi-origin, both sent
    through and downloaded from WhatsApp) confirmed the Primary item
    carries its own Item:Length (JPEG size excluding the XMP segment
    itself) and Item:Padding (byte length of the marker between EOI and
    the video) -- not just the MotionPhoto item, which is all earlier
    versions of this function wrote.

    Uses the exact values from the smaller of the two confirmed samples:
    EOI-based primary_length=228475, padding=24 (matching
    WHATSAPP_MOTION_MARKER's length), video Item:Length=414299.
    """
    xmp = build_motion_photo_xmp(
        video_length_bytes=414299,
        primary_length=228475,
        primary_padding=24,
        include_legacy_microvideo_tags=False,
    )
    assert b'Item:Semantic="Primary"' in xmp
    assert b'Item:Length="228475"' in xmp
    assert b'Item:Padding="24"' in xmp
    # The MotionPhoto item's own Length must be unaffected/independent.
    assert parse_video_length_from_xmp(xmp) == 414299


def test_primary_padding_defaults_to_zero() -> None:
    xmp = build_motion_photo_xmp(video_length_bytes=100, primary_length=1000)
    assert b'Item:Padding="0"/>\n          </rdf:li>\n          <rdf:li' in xmp


def test_legacy_microvideo_tags_on_by_default() -> None:
    xmp = build_motion_photo_xmp(video_length_bytes=1234567, primary_length=9999999)
    assert has_legacy_microvideo_tags(xmp) is True
    assert b'GCamera:MicroVideo="1"' in xmp
    assert b'GCamera:MicroVideoVersion="1"' in xmp
    assert b'GCamera:MicroVideoOffset="1234567"' in xmp
    assert b'GCamera:MicroVideoPresentationTimestampUs="0"' in xmp


def test_legacy_microvideo_tags_can_be_disabled() -> None:
    xmp = build_motion_photo_xmp(
        video_length_bytes=1234567, primary_length=9999999, include_legacy_microvideo_tags=False
    )
    assert has_legacy_microvideo_tags(xmp) is False
    assert b"MicroVideo" not in xmp
    # The current-format tags must still be present regardless.
    assert has_motion_photo_flag(xmp) is True


def test_legacy_microvideo_offset_matches_item_length() -> None:
    xmp = build_motion_photo_xmp(video_length_bytes=999, primary_length=5000)
    assert parse_video_length_from_xmp(xmp) == 999
    assert b'GCamera:MicroVideoOffset="999"' in xmp


def test_xmp_still_well_formed_with_legacy_tags() -> None:
    """Adding the legacy attribute block must not break XML well-formedness."""
    xmp = build_motion_photo_xmp(video_length_bytes=555, primary_length=5000)
    assert has_container_item_element(xmp) is True
    assert required_namespaces_present(xmp) is True
