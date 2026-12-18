{% if focus_list %}<!-- No progress bar here either - see the itemlayout's own comment. -->{% else %}<!-- No progress bar on a season poster (removed 2026-09-11, on request).
     It only ever appeared on one poster per show - fillSeasons()
     (mixins/seasons.py) latched the first non-Specials season that
     wasn't fully watched and gave that one alone a bar - which is
     "where the earliest gap is", not "where you left off": on a show
     with an earlier part-watched season it contradicted both the row's
     own on-deck-driven Play button and the user's actual position, and
     on the common cases (nothing started, or the next season not begun)
     it computed 0% and rendered nothing at all. The per-episode bars on
     the Episodes screen (script-plex-episodes.xml.tpl) and the Related
     row's own below are unaffected - those are about one video each. -->{% endif %}
{% include "includes/card_title_label.xml.tpl" with y=369 & h=30 %}
<control type="label">
    <scroll>false</scroll>
    <posx>0</posx>
    <posy>{{ vscale(399) }}</posy>
    <width>240</width>
    <height>{{ vscale(24) }}</height>
    <font>font10</font>
    <align>center</align>
    <textcolor>AAFFFFFF</textcolor>
    <label>$INFO[ListItem.Property(episode.count)]</label>
</control>
