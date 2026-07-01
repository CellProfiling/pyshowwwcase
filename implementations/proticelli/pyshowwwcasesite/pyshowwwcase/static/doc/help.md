ProtiCelli
======
An inference webapp for generating protein expression images using ProtiCelli. It takes reference microscopy channels (DAPI, tubulin, ER) as input and generates predicted protein expression patterns.

Usage guide
===========
- Create a project
- Access the project folder by clicking its name
- Upload the cell crop (masked) images you want to work with:
    - ProtiCelli uses natively 512x512 normalized (-1 to 1) 3 or 4-channel TIFF (DAPI, Antibody [Optional], Tubulin, ER) with shape (H, W, C)
    - Alternatively, you can input 3-4 (Antibody optional) single channel 1024x1024 images with the HPA pixel to micron ratio (0.0800885) that will be automatically processed to ProtiCelli format
- Go back to the main project page and press the Run icon
- Input the desired fields
- Once the run has finished (check the status icon over the page title), press the Show icon to see the results
- You can download all calculated files by pressing the Download icon

Demo
----
Please login with the user 'proticelli' (no password) to see a demo project

Samples
-------
There's some sample images from the HPA available to download that can be used to test this application. Find them [here](https://ell-vault.stanford.edu/dav/fredbn/www/proticelli/samples.zip) 