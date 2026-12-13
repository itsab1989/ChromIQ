# The DCP camera profile in Lightroom and Camera Raw

**Valid from ChromIQ 4.3.106.**

Adobe Lightroom Classic, Lightroom and Adobe Camera Raw (in Photoshop and
Bridge) use **DCP** camera profiles. ChromIQ makes one from the **raw file** of
a photo of a chart you printed and measured: the
[camera guide](camera-profiles.md) shows how (parts A to D and G). This guide
starts after the build.

## Step 1: install the DCP

After a build that wrote a DCP, the window shows **INSTALL DCP (LIGHTROOM /
CAMERA RAW)** below INSTALL ICC PROFILE:

![The two install buttons](../issue223_howto/en-h13-install-buttons-4405.png)

Press it. It copies the DCP into Camera Raw's own camera profiles folder, which
Lightroom Classic, Lightroom and Camera Raw all read:

- on a Mac: `~/Library/Application Support/Adobe/CameraRaw/CameraProfiles`
- on Windows: `C:\Users\<you>\AppData\Roaming\Adobe\CameraRaw\CameraProfiles`

The log says "[OK] DCP camera profile installed: …" with the name the profile
will have. If a file of that name is already there, ChromIQ asks before it
replaces it. These programs do not run on Linux, so there is no button there.

You can also copy the `.dcp` file into that folder yourself. It is next to
your raw photo (for a chart with several pages, in the run folder next to the
chart; the log names the place).

## Step 2: restart

**Quit Lightroom or Photoshop and start it again.** They read the folder only
when they start.

## Step 3: choose the profile

The DCP is made for **one camera model**: it is offered only for raw photos
from that camera, under the name it carries (the Profile description of the
ChromIQ window, or the file name when that was empty).

- **Camera Raw** (Photoshop, Bridge): open a raw photo from that camera. In the
  **Edit** panel, open the **Profile** list at the top, or click the
  four-squares button beside it to open the **Profile browser**, and choose
  the profile.
- **Lightroom Classic**: in the **Develop** module, **Basic** panel, the
  **Profile** list, or the four-squares button for the **Profile browser**.
- **Lightroom**: **Edit** panel, **Profile**, then **Browse**.

Here is Camera Raw 19 in Photoshop (German interface) with a ChromIQ DCP
chosen in the Profile list ("Profil"); the profile is called "ChromIQ M8 test"
because it was a test DCP for a Leica M8 file:

![A ChromIQ DCP chosen in Camera Raw](../issue223_howto/25-camera-raw-chromiq-dcp.png)

If it is not listed:

- the photo is from **another camera model** than the one in "Camera model
  name". The name must be exactly the one Adobe uses for the camera (the (i)
  of that row explains it);
- Lightroom or Photoshop was not restarted;
- the photo is a JPEG or a TIFF: DCP profiles are for raw photos only.

## Step 4: white balance

A DCP profile does not fix the white balance: set it as usual, for example with
the white balance picker on a grey card photographed in the same light. A DCP
made with two or three lights (see the (i) of "Second light from") lets
Lightroom and Camera Raw follow a change of light between them.

---

RawTherapee also uses DCP files: on its **Color** tab, under **Input Profile**,
choose **Custom** and pick the `.dcp` file.

See also: the [FAQ](../FAQ.md).
