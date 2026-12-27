{# The header's audio widget: the collapsed art thumbnail (204) and, on focus, its track-info popout.
   audio_onleft is where 204's Left goes when the section-tabs row (320) is not on screen. #}
<control type="group">
    <visible>Player.HasAudio + String.IsEmpty(Window(10000).Property(script.plex.theme_playing))</visible>
    {# 360r matches default.xml.tpl's own header widget - same collapsed-thumbnail/popout design,
       see that file's copy of this group for the full layout reasoning. onleft prefers the
       section-tabs row (320, includes/section_tabs.xml.tpl) when it's actually on screen -
       the symmetric return path for that row's own onright into this widget - falling back to
       the sidebar rail (9001) when there's no tab row to land on. #}
    <posx>360r</posx>
    <posy>0</posy>
    {# Collapsed to just the art thumbnail: 63x63, rounded through square-mask.png with the mask pinned
       to the control's own bounds - the corner treatment the music library's track rows use
       (includes/track_row.xml.tpl), at a smaller size. Centred in the 135px header (36 above and
       below). No zoom on focus - the ring below is the whole focus treatment. #}
    <control type="group">
        <control type="button" id="204">
            <posx>0</posx>
            <posy>{{ vscale(31) }}</posy>
            <width>63</width>
            <height>{{ vscale(63) }}</height>
            <onleft condition="Control.IsVisible(320)">320</onleft><onleft>{{ audio_onleft }}</onleft>
            <ondown>50</ondown>
            <texturefocus>-</texturefocus>
            <texturenofocus>-</texturenofocus>
            <label> </label>
        </control>
        <control type="image">
            <posx>0</posx>
            <posy>{{ vscale(31) }}</posy>
            <width>63</width>
            <height>{{ vscale(63) }}</height>
            <texture diffuse="script.plex/masks/square-mask.png">$INFO[Player.Art(thumb)]</texture>
            <aspectratio scalediffuse="false">scale</aspectratio>
        </control>
        {# Focus ring: the music grid's recipe (script-plex-squares.xml.tpl) - a flat white square diffused
           through an RGBA ring mask, tinted FFE9A20D, in a box 6px larger than the art at -3 on both axes.
           Its own mask rather than the shared ring-mask-square.png, though: that one is a 3px ring at its
           488px authored size, which scales to ~0.4px in a 69px box and all but disappears. This mask is
           authored at 69px native with a 2px ring, its corner radius square-mask.png's own (~2px at 63px)
           plus the 3px offset. selected.png's 9-slice border was rejected here long ago for the mirror-image
           reason - its stroke width is baked into the source pixels and can't be scaled down. #}
        <control type="image">
            <visible>Control.HasFocus(204)</visible>
            <posx>-3</posx>
            <posy>{{ vscale(28) }}</posy>
            <width>69</width>
            <height>{{ vscale(69) }}</height>
            <texture>script.plex/masks/ring-mask-square-69.png</texture>
            <colordiffuse>FFE9A20D</colordiffuse>
        </control>
    </control>

    <control type="group">
        <visible>Control.HasFocus(204)</visible>
        <animation effect="fade" start="0" end="100" time="120" reversible="true">Visible</animation>
        {# Extends over the time label by design - this group is declared after it, so it draws on top rather
           than shifting it. Card is 75 tall around the 63px art (6px beyond it top and bottom), starting
           12px past the art's right edge; text/progress sit 15px inside it. Title over artist, both font8,
           in the track rows' colours (includes/track_row.xml.tpl): white title, AAFFFFFF artist. #}
        <control type="image">
            <posx>75</posx>
            <posy>{{ vscale(25) }}</posy>
            <width>260</width>
            <height>{{ vscale(75) }}</height>
            <texture colordiffuse="E0000000" border="10">script.plex/white-square-rounded.png</texture>
        </control>
        <control type="label">
            <posx>90</posx>
            <posy>{{ vscale(35) }}</posy>
            <width>230</width>
            <height>{{ vscale(20) }}</height>
            <font>font8</font>
            <align>left</align>
            <aligny>center</aligny>
            <textcolor>FFFFFFFF</textcolor>
            <info>MusicPlayer.Title</info>
        </control>
        <control type="label">
            <posx>90</posx>
            <posy>{{ vscale(59) }}</posy>
            <width>230</width>
            <height>{{ vscale(20) }}</height>
            <font>font8</font>
            <align>left</align>
            <aligny>center</aligny>
            <textcolor>AAFFFFFF</textcolor>
            <info>MusicPlayer.Artist</info>
        </control>
        <control type="progress">
            <description>Progressbar</description>
            <posx>90</posx>
            <posy>{{ vscale(89) }}</posy>
            <width>230</width>
            <height>{{ vscale(1) }}</height>
            <texturebg colordiffuse="9AFFFFFF">script.plex/white-square-1px.png</texturebg>
            <lefttexture>-</lefttexture>
            <midtexture colordiffuse="FFCC7B19">script.plex/white-square-1px.png</midtexture>
            <righttexture>-</righttexture>
            <overlaytexture>-</overlaytexture>
            <info>Player.Progress</info>
        </control>
    </control>
</control>
