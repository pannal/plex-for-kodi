<!-- A "See more" grid's square tile (see_more.xml.tpl's square grids): the Recommended square row's
     own card (hub_itemlayout_square.xml.tpl / hub_focusedlayout_square.xml.tpl - 240x240 art, a
     real photo letterboxed whole, the progress pill, a 104% zoom and the square ring when focused)
     with up to three caption lines under it (grid_tile_captions.xml.tpl), at the row's own 250 and
     27 apart.

     Params:
       focused - True inside a focusedlayout
       py      - the card's top inside the cell -->
<control type="group">
    <posx>5</posx>
    <posy>{{ py|vscale }}</posy>
    <control type="group">
        <visible>String.IsEmpty(ListItem.Property(is.boundary))</visible>
{% if focused %}
        <!-- 123 = the art's centre in this group's own frame (3 inset + 240/2) -->
        <animation effect="zoom" start="100" end="104" time="100" center="123,{{ vscale(123) }}" reversible="false">Focus</animation>
        <animation effect="zoom" start="104" end="100" time="100" center="123,{{ vscale(123) }}" reversible="false">UnFocus</animation>
{% endif %}
        {% include "includes/square_card_shadow.xml.tpl" %}
        <control type="group">
            <posx>3</posx>
            <posy>{{ vscale(3) }}</posy>
            <control type="image">
                <!-- the fill a letterboxed photo shows on (is.photo) -->
                <visible>!String.IsEmpty(ListItem.Property(is.photo))</visible>
                <posx>0</posx>
                <posy>0</posy>
                <width>240</width>
                <height>{{ vscale(240) }}</height>
                <texture>script.plex/masks/square-mask.png</texture>
                <colordiffuse>FF191B1E</colordiffuse>
            </control>
            <!-- The placeholder card, under the art while it loads (see hub_itemlayout_poster.xml.tpl) -->
            <control type="image">
                <visible>String.IsEmpty(ListItem.Property(is.photo))</visible>
                <posx>0</posx>
                <posy>0</posy>
                <width>240</width>
                <height>{{ vscale(240) }}</height>
                <texture>script.plex/masks/square-mask.png</texture>
                <colordiffuse>0AFFFFFF</colordiffuse>
            </control>
            <control type="image">
                <visible>String.IsEmpty(ListItem.Property(is.photo))</visible>
                <posx>0</posx>
                <posy>0</posy>
                <width>240</width>
                <height>{{ vscale(240) }}</height>
                <texture background="true" diffuse="script.plex/masks/square-mask.png" fallback="$INFO[ListItem.Property(thumb.fallback)]">$INFO[ListItem.Thumb]</texture>
                <aspectratio scalediffuse="false">scale</aspectratio>
            </control>
            <control type="image">
                <visible>!String.IsEmpty(ListItem.Property(is.photo))</visible>
                <posx>0</posx>
                <posy>0</posy>
                <width>240</width>
                <height>{{ vscale(240) }}</height>
                <texture background="true" diffuse="script.plex/masks/square-mask.png" fallback="$INFO[ListItem.Property(thumb.fallback)]">$INFO[ListItem.Thumb]</texture>
                <aspectratio scalediffuse="false">keep</aspectratio>
            </control>
            {% include "includes/card_progress_bar.xml.tpl" with x=8 & y=232 & w=224 & h=5 & mask="progress-bar-mask-224.png" %}
            {% include "includes/grid_tile_captions.xml.tpl" with focused=focused & top1=250 & top2=280 & top3=305 %}
        </control>
{% if focused %}
        <control type="image">
            <visible>Control.HasFocus(101)</visible>
            <posx>0</posx>
            <posy>0</posy>
            <width>246</width>
            <height>{{ vscale(246) }}</height>
            <texture>script.plex/masks/ring-mask-square.png</texture>
            <colordiffuse>FFE9A20D</colordiffuse>
        </control>
{% endif %}
    </control>
</control>
