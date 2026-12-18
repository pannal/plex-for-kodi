<!-- A "See more" grid's poster tile (see_more.xml.tpl's poster grids): the library poster grid's own
     card (script-plex-posters.xml.tpl - 240x360 art, the watched corner, the progress pill, a 104%
     zoom and the ring when focused) with up to three caption lines under it (see_more labels,
     spec ~/.claude/plans/see-all-grid.md): ListItem.Label, ListItem.Label2 - or a rating's logo and
     score (rating.image / rating, Top Rated TV) in its place - and ListItem.Property(line3). The
     square grid's caption style (hub_itemlayout_square.xml.tpl): font10, 27 apart, the first line
     bright and the rest dimmed.

     Params:
       focused - True inside a focusedlayout
       py      - the card's top inside the cell -->
<control type="group">
    <posx>5</posx>
    <posy>{{ py|vscale }}</posy>
    <control type="group">
        <visible>String.IsEmpty(ListItem.Property(is.boundary))</visible>
{% if focused %}
        <!-- the ring's centre, which the poster shares: 123,183 -->
        <animation effect="zoom" start="100" end="104" time="100" center="123,{{ vscale(183) }}" reversible="false">Focus</animation>
        <animation effect="zoom" start="104" end="100" time="100" center="123,{{ vscale(183) }}" reversible="false">UnFocus</animation>
{% endif %}
        {% include "includes/poster_card.xml.tpl" with captions="includes/grid_tile_captions.xml.tpl" & focused=focused & top1=371 & top2=401 & top3=426 %}
{% if focused %}
        <control type="image">
            <visible>Control.HasFocus(101)</visible>
            <posx>0</posx>
            <posy>0</posy>
            <width>246</width>
            <height>{{ vscale(366) }}</height>
            <texture>script.plex/masks/ring-mask-poster.png</texture>
            <colordiffuse>FFE9A20D</colordiffuse>
        </control>
{% endif %}
    </control>
</control>
