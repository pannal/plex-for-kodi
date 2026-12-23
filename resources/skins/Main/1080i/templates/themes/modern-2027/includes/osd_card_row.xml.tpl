<!-- An OSD card row below the video player's timeline: the chapters (group 500 / list 501) and the play queue
     (group 510 / list 511), stacked - down from the timeline reaches the chapters, down again the queue. Each is
     never seen until it has focus, and then cross-fades in where the seekbar, times, buttons and skip button were
     (they fade out while either row has focus); up goes back the way it came.
     Never hidden while unfocused, only faded to nothing (the reversible Conditional below): Kodi only runs a list's
     scroll while it's drawn, so this way SeekDialog.syncRows() can move a row onto the playing chapter or item out of
     sight - selected as it took focus, the scroll played during the fade-in. Group 801's own delayed Hidden fade
     keeps it drawn while the OSD closes, so leaving the OSD from a row fades it out too rather than leaving that to
     replay on the next open. An empty row can't take focus, so Kodi passes over it to the next one in the same
     direction (its own onup/ondown) - hence the enable condition as well, and the chapters' ondown to the queue.
     Each item: art, its name, and a smaller line under it (the 'sub' property - a chapter's start time; a queue
     item's S/E, show and length, or a film's year and length), gold on the queue's playing item ('playing'), which
     also gets post-play's play overlay on its art.
     Full screen width; 300x168 art (SeekDialog.CHAPTER_THUMB_DIM requests it at that size), 40 apart, the first at
     x 40 under the header. Header 779, list 809-1049: the layouts start 12 down so the focused item's zoom and ring
     (about 7px above the art) stay inside the list, which clips to its own box.
     A fixedlist like the other screens' hub rows: focus stays in the first slot and the items scroll under it.
     movement = itemsPerPage - 1, itemsPerPage being (1920 - 340) / 340 + 1 = 5; without it Kodi pins the focus slot
     from item 1 and leaves blank space past the last item.
     letterbox: the chapters' pictures (chapter thumbnails, preview pictures) come at the film's own shape - 320x132
     for a 1920x800 file - so they're fitted whole into the 16:9 card over black, as the film sits on a 16:9 screen,
     rather than cropped; the queue's art is cropped to fill. A chapter with no picture gets a film strip on its
     dark card.
     Uses: group_id, list_id, label_prop (the header's window property), enable_prop (set while the row has items),
     onup, ondown, letterbox. -->
<control type="group" id="{{ group_id }}">
    {% if core.panel_crossfade %}
    <animation type="Conditional" condition="!Control.HasFocus({{ list_id }})" reversible="true">
        <effect type="fade" start="100" end="0" time="180" />
        <effect type="slide" start="0,0" end="0,{{ vscale(301) }}" time="180" tween="cubic" easing="out" />
    </animation>
    {% else %}
    <animation effect="fade" start="100" end="0" time="0" reversible="true" condition="!Control.HasFocus({{ list_id }})">Conditional</animation>
    {% endif %}
    <posx>0</posx>
    <posy>{{ vscale(779) }}</posy>
    <width>1920</width>
    <!-- Header aligned to the 60px safe-zone grid, paired with right-aligned drawer tab pills. -->
    <control type="label">
        <posx>60</posx>
        <posy>{{ vscale(-5) }}</posy>
        <width>1400</width>
        <height>{{ vscale(30) }}</height>
        <font>font25_title</font>
        <align>left</align>
        <aligny>center</aligny>
        <textcolor>FFFFFFFF</textcolor>
        <!-- the row titles' shadow elsewhere (Recommended's, album_track_row.xml.tpl's) -->
        <shadowcolor>66000000</shadowcolor>
        <label>$INFO[Window.Property({{ label_prop }})]</label>
    </control>
    <!-- Right-aligned localized drawer tab pills at right=60, highlighting the active drawer with a gold dot. -->
    <control type="grouplist">
        <right>60</right>
        <posy>{{ vscale(-6) }}</posy>
        <width>400</width>
        <height>{{ vscale(32) }}</height>
        <align>right</align>
        <orientation>horizontal</orientation>
        <itemgap>8</itemgap>
        {% for prop, label_prop, active_id, pill_w in (("has.chapters", "chapters.label", 501, 148), ("has.queue", "queue.label", 511, 176)) %}
        <control type="group">
            <visible>!String.IsEmpty(Window.Property({{ prop }}))</visible>
            <width>{{ pill_w }}</width>
            <height>{{ vscale(32) }}</height>
            <control type="image">
                <posx>0</posx>
                <posy>0</posy>
                <width>{{ pill_w }}</width>
                <height>{{ vscale(32) }}</height>
                <texture border="10">script.plex/menu/row-focus-10.png</texture>
                <colordiffuse>{% if list_id == active_id %}E03A3A40{% else %}CC1E1E22{% endif %}</colordiffuse>
            </control>
            <control type="image">
                <posx>0</posx>
                <posy>0</posy>
                <width>{{ pill_w }}</width>
                <height>{{ vscale(32) }}</height>
                <texture border="10">script.plex/menu/row-border-10.png</texture>
                <colordiffuse>{% if list_id == active_id %}55FFFFFF{% else %}26FFFFFF{% endif %}</colordiffuse>
            </control>
            <control type="grouplist">
                <posx>0</posx>
                <posy>0</posy>
                <width>{{ pill_w }}</width>
                <height>{{ vscale(32) }}</height>
                <align>center</align>
                <orientation>horizontal</orientation>
                <itemgap>6</itemgap>
                <usecontrolcoords>true</usecontrolcoords>
                {% if list_id == active_id %}
                <control type="image">
                    <posy>{{ vscale(12) }}</posy>
                    <width>8</width>
                    <height>{{ vscale(8) }}</height>
                    <aspectratio>keep</aspectratio>
                    <texture>script.plex/menu/radio-dot.png</texture>
                    <colordiffuse>FFE5A00D</colordiffuse>
                </control>
                {% endif %}
                <control type="label">
                    <width min="1" max="{{ pill_w - 30 }}">auto</width>
                    <height>{{ vscale(32) }}</height>
                    <font>font8</font>
                    <aligny>center</aligny>
                    <scroll>false</scroll>
                    <textcolor>{% if list_id == active_id %}FFFFFFFF{% else %}99E9E6E7{% endif %}</textcolor>
                    <label>$INFO[Window.Property({{ label_prop }})]</label>
                </control>
            </control>
        </control>
        {% endfor %}
    </control>
    <control type="fixedlist" id="{{ list_id }}">
        <enable>!String.IsEmpty(Window.Property({{ enable_prop }}))</enable>
        <hitrect x="-20" y="-20" w="10" h="10" />
        <posx>0</posx>
        <posy>{{ vscale(30) }}</posy>
        <width>1920</width>
        <height>{{ vscale(240) }}</height>
        <onup>{{ onup }}</onup>
        <ondown>{{ ondown }}</ondown>
        <!-- Dead stops at both ends: with no onleft/onright of its own, a list wraps round. -->
        <onleft>noop</onleft>
        <onright>noop</onright>
        <focusposition>0</focusposition>
        <movement>4</movement>
        <scrolltime>200</scrolltime>
        <orientation>horizontal</orientation>
        <preloaditems>4</preloaditems>
        <!-- The 16:9 card treatment (hub_focusedlayout_ar16x9.xml.tpl), made for this 300x168 art the way Categories
             made it for its 399 (script-plex-genres.xml.tpl): rounded corners from masks/ar16x9-mask-300.png and a
             ring from masks/ring-mask-ar16x9-300.png, both drawn at this size (4x) rather than the 512x288 card's
             stretched, which would shrink the corners and thin the ring - art corners 11, ring 3 out each side, a
             2px stroke 1 clear of the art, corners 14. The focused art zooms 104% about its own centre; 168, not
             169, so that zoom leaves it centred in its ring at 1080p. The fallback sits under the art with the same
             mask and box, so their corners can't disagree. -->
        <itemlayout width="340">
            <control type="group">
                <!-- A dark card under the placeholder: aligned to the 60px safe-zone grid under the header. -->
                <control type="image">
                    <posx>60</posx>
                    <posy>{{ vscale(12) }}</posy>
                    <width>300</width>
                    <height>{{ vscale(168) }}</height>
                    <texture>script.plex/masks/ar16x9-mask-300.png</texture>
                    <colordiffuse>FF262626</colordiffuse>
                </control>
                <control type="image">
                    <visible>String.IsEmpty(ListItem.Property(spoiler))</visible>
                    <posx>60</posx>
                    <posy>{{ vscale(12) }}</posy>
                    <width>300</width>
                    <height>{{ vscale(168) }}</height>
                    <texture diffuse="script.plex/masks/ar16x9-mask-300.png">script.plex/thumb_fallbacks/movie16x9.png</texture>
                    <aspectratio scalediffuse="false">scale</aspectratio>
                    <colordiffuse>FFAAAAAA</colordiffuse>
                </control>
                {% if letterbox %}
                <control type="image">
                    <visible>String.IsEmpty(ListItem.Thumb) + String.IsEmpty(ListItem.Property(spoiler))</visible>
                    <posx>186</posx>
                    <posy>{{ vscale(72) }}</posy>
                    <width>48</width>
                    <height>{{ vscale(48) }}</height>
                    <texture>script.plex/modern-2027/home/type/movie.png</texture>
                    <colordiffuse>66FFFFFF</colordiffuse>
                </control>
                <control type="image">
                    <visible>!String.IsEmpty(ListItem.Thumb)</visible>
                    <posx>60</posx>
                    <posy>{{ vscale(12) }}</posy>
                    <width>300</width>
                    <height>{{ vscale(168) }}</height>
                    <texture>script.plex/masks/ar16x9-mask-300.png</texture>
                    <colordiffuse>FF000000</colordiffuse>
                </control>
                {% endif %}
                <control type="image">
                    <posx>60</posx>
                    <posy>{{ vscale(12) }}</posy>
                    <width>300</width>
                    <height>{{ vscale(168) }}</height>
                    <texture background="true" diffuse="script.plex/masks/ar16x9-mask-300.png">$INFO[ListItem.Thumb]</texture>
                    <aspectratio scalediffuse="false">{% if letterbox %}keep{% else %}scale{% endif %}</aspectratio>
                    <colordiffuse>FFAAAAAA</colordiffuse>
                </control>
                <control type="group">
                    <visible>!String.IsEmpty(ListItem.Property(spoiler))</visible>
                    <control type="image">
                        <posx>60</posx>
                        <posy>{{ vscale(12) }}</posy>
                        <width>300</width>
                        <height>{{ vscale(168) }}</height>
                        <texture>script.plex/masks/ar16x9-mask-300.png</texture>
                        <colordiffuse>FF262626</colordiffuse>
                    </control>
                    <control type="image">
                        <posx>186</posx>
                        <posy>{{ vscale(72) }}</posy>
                        <width>48</width>
                        <height>{{ vscale(48) }}</height>
                        <texture>script.plex/indicators/hidden.png</texture>
                        <colordiffuse>66FFFFFF</colordiffuse>
                    </control>
                </control>
                <!-- Currently playing item: bottom-left NOW pill matching now-playing-final-drawer.png -->
                <control type="group">
                    <visible>!String.IsEmpty(ListItem.Property(playing))</visible>
                    <posx>72</posx>
                    <posy>{{ vscale(142) }}</posy>
                    <control type="image">
                        <posx>0</posx>
                        <posy>0</posy>
                        <width>76</width>
                        <height>{{ vscale(24) }}</height>
                        <texture border="8">script.plex/menu/row-focus-10.png</texture>
                        <colordiffuse>CC141416</colordiffuse>
                    </control>
                    <control type="image">
                        <posx>0</posx>
                        <posy>0</posy>
                        <width>76</width>
                        <height>{{ vscale(24) }}</height>
                        <texture border="8">script.plex/menu/row-border-10.png</texture>
                        <colordiffuse>99E5A00D</colordiffuse>
                    </control>
                    <control type="label">
                        <posx>4</posx>
                        <posy>0</posy>
                        <width>68</width>
                        <height>{{ vscale(24) }}</height>
                        <font>font8</font>
                        <align>center</align>
                        <aligny>center</aligny>
                        <scroll>true</scroll>
                        <textcolor>FFE5A00D</textcolor>
                        <label>[UPPERCASE]$ADDON[{{ core.addon_id }} 35222][/UPPERCASE]</label>
                    </control>
                </control>
                <control type="label">
                    <posx>60</posx>
                    <posy>{{ vscale(188) }}</posy>
                    <width>300</width>
                    <height>{{ vscale(24) }}</height>
                    <font>font20_title</font>
                    <align>left</align>
                    <aligny>center</aligny>
                    <textcolor>CCFFFFFF</textcolor>
                    <label>$INFO[ListItem.Label]</label>
                </control>
                <control type="label">
                    <visible>String.IsEmpty(ListItem.Property(playing))</visible>
                    <posx>60</posx>
                    <posy>{{ vscale(212) }}</posy>
                    <width>300</width>
                    <height>{{ vscale(24) }}</height>
                    <font>font8</font>
                    <align>left</align>
                    <aligny>center</aligny>
                    <textcolor>99FFFFFF</textcolor>
                    <label>$INFO[ListItem.Property(sub)]</label>
                </control>
                <control type="label">
                    <visible>!String.IsEmpty(ListItem.Property(playing))</visible>
                    <posx>60</posx>
                    <posy>{{ vscale(212) }}</posy>
                    <width>300</width>
                    <height>{{ vscale(24) }}</height>
                    <font>font8</font>
                    <align>left</align>
                    <aligny>center</aligny>
                    <textcolor>CCE5A00D</textcolor>
                    <label>$INFO[ListItem.Property(sub)]</label>
                </control>
            </control>
        </itemlayout>
        <focusedlayout width="340">
            <control type="group">
                <control type="group">
                    <!-- 210,96 = the art's centre (60 + 300/2, 12 + 168/2) -->
                    <animation effect="zoom" start="100" end="104" time="100" center="210,{{ vscale(96) }}" reversible="false">Focus</animation>
                    <animation effect="zoom" start="104" end="100" time="100" center="210,{{ vscale(96) }}" reversible="false">UnFocus</animation>
                    <control type="image">
                        <posx>60</posx>
                        <posy>{{ vscale(12) }}</posy>
                        <width>300</width>
                        <height>{{ vscale(168) }}</height>
                        <texture>script.plex/masks/ar16x9-mask-300.png</texture>
                        <colordiffuse>FF262626</colordiffuse>
                    </control>
                    <control type="image">
                        <visible>String.IsEmpty(ListItem.Property(spoiler))</visible>
                        <posx>60</posx>
                        <posy>{{ vscale(12) }}</posy>
                        <width>300</width>
                        <height>{{ vscale(168) }}</height>
                        <texture diffuse="script.plex/masks/ar16x9-mask-300.png">script.plex/thumb_fallbacks/movie16x9.png</texture>
                        <aspectratio scalediffuse="false">scale</aspectratio>
                    </control>
                    {% if letterbox %}
                    <control type="image">
                        <visible>String.IsEmpty(ListItem.Thumb) + String.IsEmpty(ListItem.Property(spoiler))</visible>
                        <posx>186</posx>
                        <posy>{{ vscale(72) }}</posy>
                        <width>48</width>
                        <height>{{ vscale(48) }}</height>
                        <texture>script.plex/modern-2027/home/type/movie.png</texture>
                        <colordiffuse>B3FFFFFF</colordiffuse>
                    </control>
                    <control type="image">
                        <visible>!String.IsEmpty(ListItem.Thumb)</visible>
                        <posx>60</posx>
                        <posy>{{ vscale(12) }}</posy>
                        <width>300</width>
                        <height>{{ vscale(168) }}</height>
                        <texture>script.plex/masks/ar16x9-mask-300.png</texture>
                        <colordiffuse>FF000000</colordiffuse>
                    </control>
                    {% endif %}
                    <control type="image">
                        <posx>60</posx>
                        <posy>{{ vscale(12) }}</posy>
                        <width>300</width>
                        <height>{{ vscale(168) }}</height>
                        <texture background="true" diffuse="script.plex/masks/ar16x9-mask-300.png">$INFO[ListItem.Thumb]</texture>
                        <aspectratio scalediffuse="false">{% if letterbox %}keep{% else %}scale{% endif %}</aspectratio>
                    </control>
                    <control type="group">
                        <visible>!String.IsEmpty(ListItem.Property(spoiler))</visible>
                        <control type="image">
                            <posx>60</posx>
                            <posy>{{ vscale(12) }}</posy>
                            <width>300</width>
                            <height>{{ vscale(168) }}</height>
                            <texture>script.plex/masks/ar16x9-mask-300.png</texture>
                            <colordiffuse>FF262626</colordiffuse>
                        </control>
                        <control type="image">
                            <posx>186</posx>
                            <posy>{{ vscale(72) }}</posy>
                            <width>48</width>
                            <height>{{ vscale(48) }}</height>
                            <texture>script.plex/indicators/hidden.png</texture>
                            <colordiffuse>B3FFFFFF</colordiffuse>
                        </control>
                    </control>
                    <control type="group">
                        <visible>!String.IsEmpty(ListItem.Property(playing))</visible>
                        <posx>72</posx>
                        <posy>{{ vscale(142) }}</posy>
                        <control type="image">
                            <posx>0</posx>
                            <posy>0</posy>
                            <width>76</width>
                            <height>{{ vscale(24) }}</height>
                            <texture border="8">script.plex/menu/row-focus-10.png</texture>
                            <colordiffuse>CC141416</colordiffuse>
                        </control>
                        <control type="image">
                            <posx>0</posx>
                            <posy>0</posy>
                            <width>76</width>
                            <height>{{ vscale(24) }}</height>
                            <texture border="8">script.plex/menu/row-border-10.png</texture>
                            <colordiffuse>B3E5A00D</colordiffuse>
                        </control>
                        <control type="label">
                            <posx>4</posx>
                            <posy>0</posy>
                            <width>68</width>
                            <height>{{ vscale(24) }}</height>
                            <font>font8</font>
                            <align>center</align>
                            <aligny>center</aligny>
                            <scroll>true</scroll>
                            <textcolor>FFE5A00D</textcolor>
                            <label>[UPPERCASE]$ADDON[{{ core.addon_id }} 35222][/UPPERCASE]</label>
                        </control>
                    </control>
                    <control type="image">
                        <visible>Control.HasFocus({{ list_id }})</visible>
                        <posx>57</posx>
                        <posy>{{ vscale(9) }}</posy>
                        <width>306</width>
                        <height>{{ vscale(174) }}</height>
                        <texture>script.plex/masks/ring-mask-ar16x9-300.png</texture>
                        <colordiffuse>FFE9A20D</colordiffuse>
                    </control>
                </control>
                <control type="label">
                    <posx>60</posx>
                    <posy>{{ vscale(188) }}</posy>
                    <width>300</width>
                    <height>{{ vscale(24) }}</height>
                    <font>font20_title</font>
                    <align>left</align>
                    <aligny>center</aligny>
                    <scroll>true</scroll>
                    <textcolor>FFFFFFFF</textcolor>
                    <label>$INFO[ListItem.Label]</label>
                </control>
                <control type="label">
                    <scroll>true</scroll>
                    <visible>String.IsEmpty(ListItem.Property(playing))</visible>
                    <posx>60</posx>
                    <posy>{{ vscale(212) }}</posy>
                    <width>300</width>
                    <height>{{ vscale(24) }}</height>
                    <font>font8</font>
                    <align>left</align>
                    <aligny>center</aligny>
                    <textcolor>CCFFFFFF</textcolor>
                    <label>$INFO[ListItem.Property(sub)]</label>
                </control>
                <control type="label">
                    <scroll>true</scroll>
                    <visible>!String.IsEmpty(ListItem.Property(playing))</visible>
                    <posx>60</posx>
                    <posy>{{ vscale(212) }}</posy>
                    <width>300</width>
                    <height>{{ vscale(24) }}</height>
                    <font>font8</font>
                    <align>left</align>
                    <aligny>center</aligny>
                    <textcolor>FFE5A00D</textcolor>
                    <label>$INFO[ListItem.Property(sub)]</label>
                </control>
            </control>
        </focusedlayout>
    </control>
</control>